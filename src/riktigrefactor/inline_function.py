"""Inline Function: replaces a call of a module-level function with the function's body.

The arguments are assigned to the parameters, which become locals of the caller, the body's statements run where
the call's statement was, and the returned expression takes the call's place. See docs/inline-function.md.
"""

from __future__ import annotations

import argparse
import ast
import copy
import io
import keyword
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeVar

from riktigrefactor import newer_syntax, parentheses, syntax_trees
from riktigrefactor.callers_module import FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS
from riktigrefactor.definite_assignment import AssignmentFlow, OccurrenceIndex
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.imports_of_another_file import check_no_import_only_may_mean
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.lost_comments import comment_lost
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.members_with_a_role import check_function_has_no_role
from riktigrefactor.names_in_strings import (
    find_access_by_spelling,
    global_may_be_rebound,
)
from riktigrefactor.names_set_from_outside import why_builtin_may_be_hidden_in
from riktigrefactor.names_shared_with_caller import NamesInCaller, is_read_by
from riktigrefactor.protocol import (
    InlineFunctionRequest,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    inline_function_options_from,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    UsageError,
)
from riktigrefactor.repeated_truth_tests import operand_whose_test_may_be_seen
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    BINDING_ROLES,
    Occurrence,
    OccurrenceRole,
    Scope,
    ScopeKey,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    lines_of_statement,
    newline_of,
    start_including_comments_above,
    statement_fills_its_lines,
    string_continuation_lines,
)
from riktigrefactor.strings_as_types import check_no_string_names_as_a_type
from riktigrefactor.suspect_calls import suspect_used_by
from riktigrefactor.truth_tests import truth_tests_would_change
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.verification import OffsetShifter, verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class InlineFunctionCodes:
    """The refusal codes of Inline Function (see refusal-codes.md)."""

    NOT_A_FUNCTION_CALL = "not-a-function-call"
    FUNCTION_NOT_INLINABLE = "function-not-inlinable"
    BODY_NOT_INLINABLE = "body-not-inlinable"
    LOCAL_MAY_BE_UNASSIGNED = "local-may-be-unassigned"
    CALL_NOT_INLINABLE = "call-not-inlinable"
    DEFAULT_NOT_COPYABLE = "default-not-copyable"
    LOCAL_NAME_TAKEN = "local-name-taken"
    GLOBAL_RESOLVES_DIFFERENTLY = "global-resolves-differently"
    FUNCTION_MAY_BE_UNBOUND = "function-may-be-unbound"
    FUNCTION_USED_OTHERWISE = "function-used-otherwise"
    INVALID_LOCAL_NAME = "invalid-local-name"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"


_NESTED_SCOPE_NODES = (
    ast.Lambda,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.GeneratorExp,
    *(getattr(ast, name) for name in ("TypeAlias",) if hasattr(ast, name)),
)
_SUSPENDING_NODES = (ast.Yield, ast.YieldFrom, ast.Await, ast.AsyncFor, ast.AsyncWith)
_STRING_WITH_SOURCE_TEXT_NODES = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)
FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME = SuspectPaths(
    *FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS.paths,
    "builtins.dir",
    "builtins.eval",
    "builtins.exec",
    "builtins.globals",
    "builtins.locals",
    "builtins.super",
    "builtins.vars",
    "faulthandler.dump_traceback",
    "inspect.currentframe",
    "inspect.stack",
    "sys._current_frames",
    "sys._getframe",
    "sys._getframemodulename",
    "traceback.extract_stack",
    "traceback.format_stack",
    "traceback.print_stack",
    "traceback.walk_stack",
)
_FRAME_ATTRIBUTES = {
    "_getframe",
    "currentframe",
    "_current_frames",
    "f_locals",
    "f_back",
    "f_globals",
    "f_code",
    "stack",
}
_FUNCTION_ATTRIBUTES_THAT_CHANGE_CALLS = {"__code__", "__defaults__", "__kwdefaults__"}
_NAME_ROLES = {
    OccurrenceRole.READ,
    OccurrenceRole.WRITE,
    OccurrenceRole.AUGMENTED_WRITE,
    OccurrenceRole.DELETE,
}


def _refuse(
    code: str,
    message: str,
    location: Location | None = None,
    suggestion: str | None = None,
) -> RefusalError:
    return RefusalError(code, message, location, suggestion)


_Node = TypeVar("_Node", bound=ast.AST)


@dataclass
class _Function:
    file: SourceFile
    node: ast.FunctionDef
    symbol: Symbol
    scope_path: tuple[ScopeKey, ...]
    statements_before_return: list[ast.stmt]
    returned: ast.expr
    parameter_names: list[str]
    local_symbols: dict[str, Symbol]
    """Every variable of the function's own scope, parameters included, by name."""
    occurrences_before_return: list[Occurrence]
    returned_occurrences: list[Occurrence]

    def is_internal(self, occurrence: Occurrence) -> bool:
        """A variable of the function or of a comprehension in it, as opposed to a global or a keyword's parameter."""
        return (
            occurrence.role is not OccurrenceRole.KEYWORD_ARGUMENT
            and occurrence.symbol.kind is SymbolKind.BINDING
            and occurrence.symbol.scope[: len(self.scope_path)] == self.scope_path
        )

    @property
    def body_occurrences(self) -> list[Occurrence]:
        return self.occurrences_before_return + self.returned_occurrences


@dataclass
class _Assignment:
    name: str
    value: ast.expr
    value_file: SourceFile
    value_occurrences: list[Occurrence]


@dataclass
class _CallPlan:
    file: SourceFile
    call: ast.Call
    statement: ast.stmt
    caller: Scope
    indentation: str
    assignments: list[_Assignment]
    new_names: dict[str, str]
    """The name in the caller of each local of the function that is not a reused parameter."""
    reused: dict[Symbol, Occurrence]
    """Each parameter that is the caller's own parameter of the same name, passed as is, with the argument."""
    insertion: str
    replacement: str
    statement_goes_away: bool = False
    """Whether the call's statement would only assign a variable to itself."""


@experimental_refactoring
def inline_function(request: InlineFunctionRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    at_cursor = context.bindings.occurrences_at_cursor(
        file.path, file.offset_of_position(request.position)
    )
    if not at_cursor:
        raise _refuse(RefusalCodes.NO_SYMBOL, "There is no name at the cursor.")
    function = _function_named_at(context, at_cursor[0])
    _check_new_local_names(function, request.new_local_names)
    if request.inline_all:
        check_function_has_no_role(
            context, function.symbol, function.file.location_of_node(function.node)
        )
        check_no_string_names_as_a_type(context, function.symbol.name)
        calls = _every_call(context, function)
    else:
        calls = [_call_at(context, at_cursor[0])]
    _check_function(context, function)
    plans = [
        _plan_call(context, function, call, request.new_local_names) for call in calls
    ]
    edits = []
    for plan in plans:
        line_start = plan.file.line_start_offset(
            plan.file.position_of_offset(plan.file.start_offset(plan.statement)).line
        )
        if plan.statement_goes_away:
            _, end = lines_of_statement(plan.file, plan.statement)
            edits.append(
                workspace.edit(plan.file.path, line_start, end, plan.insertion)
            )
            continue
        if plan.insertion:
            edits.append(
                workspace.edit(plan.file.path, line_start, line_start, plan.insertion)
            )
        call_start, call_end = (
            plan.file.start_offset(plan.call),
            plan.file.end_offset(plan.call),
        )
        edits.append(
            workspace.edit(plan.file.path, call_start, call_end, plan.replacement)
        )
    if request.inline_all:
        edits.append(_edit_removing_definition(context, function))
    edits.sort(key=lambda edit: (edit.file, edit.start, edit.end))
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    for plan in plans:
        _verify_plan(workspace, new_workspace, edits, function, plan)
    warnings = ()
    if request.inline_all:
        warnings = (
            *warnings_about(context, function.symbol, "would not find it"),
            *_warning_about_the_docstring(function),
        )
    return Success(workspace.root_text, tuple(edits), warnings)


def _function_named_at(context: AnalyzedWorkspace, occurrence: Occurrence) -> _Function:
    bindings = context.bindings
    origin = bindings.origin_of(occurrence.symbol)
    definitions = bindings.binding_occurrences_of(origin)
    is_definition = (
        len(definitions) == 1 and definitions[0].role is OccurrenceRole.DEFINITION
    )
    if is_definition and isinstance(definitions[0].node, ast.AsyncFunctionDef):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE, "The function is async."
        )
    if len(definitions) > 1 and any(
        isinstance(d.node, ast.FunctionDef) for d in definitions
    ):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            f"{origin.name} is bound more than once, so a call might not run this def.",
            context.file(definitions[1].file).location_of_offsets(
                definitions[1].start_offset, definitions[1].end_offset
            ),
        )
    if not (
        origin.is_module_global
        and is_definition
        and isinstance(definitions[0].node, ast.FunctionDef)
    ):
        raise _refuse(
            InlineFunctionCodes.NOT_A_FUNCTION_CALL,
            "The cursor is not on the name of a function that is defined once, by a def at module level.",
        )
    definition = definitions[0]
    file = context.file(definition.file)
    node = definitions[0].node
    module = bindings.module_of_file(file.path)
    location = file.location_of_node(node)
    if not isinstance(context.parents.of(file, node), ast.Module):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            "The def is not directly at module level.",
            location,
        )
    path = module.existing_scope_of(node).path
    body = list(node.body)
    if len(body) > 1 and _is_string_statement(body[0]):
        body = body[1:]
    last = body[-1]
    if not isinstance(last, ast.Return) or last.value is None:
        raise _refuse(
            InlineFunctionCodes.BODY_NOT_INLINABLE,
            "The body does not end in a return statement with a value.",
            location,
            "Only bodies that are statements followed by one return statement can be inlined.",
        )
    statements_before_return = body[:-1]
    in_function = [
        o for o in bindings.occurrences_in_file(file.path) if _is_inside(file, node, o)
    ]
    local_symbols = {}
    for o in in_function:
        if (
            o.role is not OccurrenceRole.KEYWORD_ARGUMENT
            and o.symbol.kind is SymbolKind.BINDING
            and o.symbol.scope == path
        ):
            local_symbols[o.symbol.name] = o.symbol
    arguments = node.args
    parameter_names = [
        a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
    ]
    body_start = file.start_offset(body[0])
    return_value_start = file.start_offset(last.value)
    return_value_end = file.end_offset(last.value)
    return _Function(
        file,
        node,
        origin,
        path,
        statements_before_return,
        last.value,
        parameter_names,
        local_symbols,
        [
            o
            for o in in_function
            if body_start <= o.start_offset and o.end_offset <= file.start_offset(last)
        ],
        [
            o
            for o in in_function
            if return_value_start <= o.start_offset and o.end_offset <= return_value_end
        ],
    )


def _is_inside(file: SourceFile, node: ast.AST, occurrence: Occurrence) -> bool:
    return file.start_offset(
        node
    ) <= occurrence.start_offset and occurrence.end_offset <= file.end_offset(node)


def _is_string_statement(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _check_new_local_names(
    function: _Function, new_local_names: Mapping[str, str]
) -> None:
    for old, new in new_local_names.items():
        if old not in function.local_symbols:
            raise _refuse(
                InlineFunctionCodes.INVALID_LOCAL_NAME,
                f"{old} is not a parameter or local variable of {function.node.name}.",
            )
        if (
            not new.isidentifier()
            or keyword.iskeyword(new)
            or unicodedata.normalize("NFKC", new) != new
        ):
            raise _refuse(
                InlineFunctionCodes.INVALID_LOCAL_NAME,
                f"{new!r} is not an identifier, is a keyword, or is not NFKC-normalized.",
            )
        if new.startswith("__"):
            raise _refuse(
                InlineFunctionCodes.INVALID_LOCAL_NAME,
                f"{new} starts with two underscores.",
            )
    if len(
        set(_name_in_caller(name, new_local_names) for name in function.local_symbols)
    ) != len(function.local_symbols):
        raise _refuse(
            InlineFunctionCodes.INVALID_LOCAL_NAME,
            "Two locals of the function would have the same name.",
        )


def _name_in_caller(name: str, new_local_names: Mapping[str, str]) -> str:
    return new_local_names.get(name, name)


def _call_at(context: AnalyzedWorkspace, occurrence: Occurrence) -> Occurrence:
    file = context.file(occurrence.file)
    parent = context.parents.of(file, occurrence.node)
    if (
        occurrence.role is OccurrenceRole.READ
        and isinstance(parent, ast.Call)
        and parent.func is occurrence.node
    ):
        return occurrence
    if occurrence.role is OccurrenceRole.DEFINITION:
        raise _refuse(
            InlineFunctionCodes.NOT_A_FUNCTION_CALL,
            "The cursor is on the def, not on a call.",
            file.location_of_offsets(occurrence.start_offset, occurrence.end_offset),
            "Put the cursor on the name of a call, or set inlineAll (--inline-all) to inline every call.",
        )
    raise _refuse(
        InlineFunctionCodes.NOT_A_FUNCTION_CALL,
        "The cursor is not on the function name of a call.",
        file.location_of_offsets(occurrence.start_offset, occurrence.end_offset),
    )


def _every_call(context: AnalyzedWorkspace, function: _Function) -> list[Occurrence]:
    for use in context.bindings.dynamic_name_uses():
        if use.kind == "dunder-all" and use.file == function.file.path:
            raise _refuse(
                InlineFunctionCodes.FUNCTION_USED_OTHERWISE,
                "The module has __all__, which may name the function, so its def cannot be deleted.",
                function.file.location_of_offsets(use.start_offset, use.end_offset),
                "Inline the calls one at a time, without inlineAll.",
            )
    check_no_import_only_may_mean(context, function.symbol)
    calls = []
    for occurrence in context.bindings.occurrences_with_origin(function.symbol):
        if (
            occurrence.role is OccurrenceRole.DEFINITION
            and occurrence.node is function.node
        ):
            continue
        file = context.file(occurrence.file)
        where = file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
        parent = context.parents.of(file, occurrence.node)
        is_call = (
            occurrence.role is OccurrenceRole.READ
            and isinstance(parent, ast.Call)
            and parent.func is occurrence.node
        )
        if not is_call or occurrence.symbol != function.symbol:
            raise _refuse(
                InlineFunctionCodes.FUNCTION_USED_OTHERWISE,
                f"{function.node.name} is used other than by calling it by name in its own module, so its def cannot "
                "be deleted.",
                where,
                "Inline the calls one at a time, without inlineAll.",
            )
        if _is_inside(function.file, function.node, occurrence):
            raise _refuse(
                InlineFunctionCodes.FUNCTION_USED_OTHERWISE,
                f"{function.node.name} calls itself, so its def cannot be deleted.",
                where,
                "Inline the calls one at a time, without inlineAll.",
            )
        calls.append(occurrence)
    return calls


def _check_function(context: AnalyzedWorkspace, function: _Function) -> None:
    node, file = function.node, function.file
    location = file.location_of_node(node)
    arguments = node.args
    _check_body(context, function)
    _check_locals_are_assigned_before_use(context, function)
    if node.decorator_list or getattr(node, "type_params", None):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            "The function has a decorator or type parameters.",
            location,
        )
    if arguments.vararg is not None or arguments.kwarg is not None:
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            "The function takes *args or **kwargs.",
            location,
        )
    if node.name.startswith("__") and node.name.endswith("__"):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            "The function has a dunder name.",
            location,
        )
    bindings = context.bindings
    is_deleted = any(
        o.role is OccurrenceRole.DELETE
        for o in bindings.occurrences_of(function.symbol)
    )
    if is_deleted or global_may_be_rebound(context, function.symbol):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            f"{node.name} may be deleted or rebound, so a call might not run this def.",
            location,
        )
    if not statement_fills_its_lines(file, node):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            "The def shares its lines with other code.",
            location,
        )
    for _, description, where in find_access_by_spelling(context, [function.symbol]):
        raise _refuse(
            InlineFunctionCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may use {node.name} by its spelling.",
            where,
        )
    for other in context.workspace.files.values():
        for candidate in ast.walk(other.tree):
            changes_calls = (
                isinstance(candidate, ast.Attribute)
                and candidate.attr in _FUNCTION_ATTRIBUTES_THAT_CHANGE_CALLS
                and not isinstance(candidate.ctx, ast.Load)
            ) or (
                isinstance(candidate, ast.Constant)
                and candidate.value in _FUNCTION_ATTRIBUTES_THAT_CHANGE_CALLS
            )
            if changes_calls:
                raise _refuse(
                    InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
                    "The workspace may change the code or defaults of a function (__code__, __defaults__, "
                    "__kwdefaults__), so a call might not run the body as written.",
                    other.location_of_node(candidate),
                )


def _check_body(context: AnalyzedWorkspace, function: _Function) -> None:
    file = function.file
    statements = [*function.statements_before_return, function.returned]
    for statement in function.statements_before_return:
        if not statement_fills_its_lines(file, statement):
            raise _refuse(
                InlineFunctionCodes.BODY_NOT_INLINABLE,
                "A statement of the body shares its line with another.",
                file.location_of_node(statement),
            )
    for statement in statements:
        for node in ast.walk(statement):
            where = file.location_of_node(node) if hasattr(node, "lineno") else None
            if isinstance(node, ast.Return):
                raise _refuse(
                    InlineFunctionCodes.BODY_NOT_INLINABLE,
                    "The body returns before its last statement.",
                    where,
                    "Only bodies that are statements followed by one return statement can be inlined.",
                )
            if isinstance(node, _NESTED_SCOPE_NODES):
                raise _refuse(
                    InlineFunctionCodes.BODY_NOT_INLINABLE,
                    "The body defines a function, lambda, class, or generator expression, which would capture the "
                    "caller's variables instead of its own.",
                    where,
                )
            if isinstance(node, _SUSPENDING_NODES) or (
                isinstance(node, ast.comprehension) and node.is_async
            ):
                raise _refuse(
                    InlineFunctionCodes.BODY_NOT_INLINABLE,
                    "The body uses yield, await, or async.",
                    where,
                )
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                raise _refuse(
                    InlineFunctionCodes.BODY_NOT_INLINABLE,
                    "The body declares a global.",
                    where,
                )
            if isinstance(node, ast.Attribute) and node.attr in _FRAME_ATTRIBUTES:
                raise _refuse(
                    InlineFunctionCodes.BODY_NOT_INLINABLE,
                    f"The body uses .{node.attr}, which may inspect the running frame.",
                    where,
                )
            suspect = suspect_used_by(
                context, file, node, FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME
            )
            if isinstance(node, ast.Name) and node.id == "__class__":
                suspect = node.id
            if suspect is not None:
                raise _refuse(
                    InlineFunctionCodes.BODY_NOT_INLINABLE,
                    f"The body uses {suspect.rstrip(',')}, which sees the function it runs in.",
                    where,
                )


def _check_locals_are_assigned_before_use(
    context: AnalyzedWorkspace, function: _Function
) -> None:
    """Every local is certainly assigned before each use, or it could see an earlier call's value in the caller."""
    module = context.bindings.module_of_file(function.file.path)
    flow = AssignmentFlow(
        context,
        function.file,
        module,
        OccurrenceIndex(module.occurrences),
        function.scope_path,
    )
    parameters = frozenset(
        function.local_symbols[name]
        for name in function.parameter_names
        if name in function.local_symbols
    )
    flow.block(function.node.body, parameters)
    exposed = set(flow.exposed.items())
    for occurrence in function.body_occurrences:
        is_deleted_local = (
            occurrence.role is OccurrenceRole.DELETE
            and function.is_internal(occurrence)
            and occurrence.symbol not in parameters
        )
        if is_deleted_local or (occurrence.symbol, occurrence.start_offset) in exposed:
            raise _refuse(
                InlineFunctionCodes.LOCAL_MAY_BE_UNASSIGNED,
                f"{occurrence.source_name} might be used before it is assigned, or is deleted; in the caller it "
                "could then have a value from earlier.",
                function.file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )


def _plan_call(
    context: AnalyzedWorkspace,
    function: _Function,
    occurrence: Occurrence,
    new_local_names: Mapping[str, str],
) -> _CallPlan:
    file = context.file(occurrence.file)
    call = context.parents.of(file, occurrence.node)
    assert isinstance(call, ast.Call)  # _call_at and _every_call refuse other uses
    location = file.location_of_node(call)
    caller = occurrence.scope
    if caller.kind is not ScopeKind.FUNCTION or not isinstance(
        caller.node, (ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        raise _refuse(
            InlineFunctionCodes.CALL_NOT_INLINABLE,
            "The call is not directly in the body of a def; at module level or in a class body, the function's "
            "locals would become globals or class attributes, and in a lambda or comprehension there is no place "
            "for its statements.",
            location,
        )
    statement = _statement_that_evaluates_the_call_first(context, file, call)
    if (
        truth_tests_would_change(
            function.returned, call, lambda node: context.parents.of(file, node)
        )
        and operand_whose_test_may_be_seen(context, function.file, function.returned)
        is not None
    ):
        raise _refuse(
            InlineFunctionCodes.TRUTH_TEST_COUNT_CHANGES,
            "The function returns a condition that Python tests by jumping, such as `a and b` or `a < b < c`, and "
            "the call is tested for truth; in its place, the operand that decides it would be tested once instead of "
            "twice.",
            location,
        )
    if not statement_fills_its_lines(file, statement):
        raise _refuse(
            InlineFunctionCodes.CALL_NOT_INLINABLE,
            "The call's statement shares its line with other code.",
            location,
        )
    _check_call_is_after_binding(context, function, occurrence)
    line_start = file.line_start_offset(
        file.position_of_offset(file.start_offset(statement)).line
    )
    indentation = file.text[line_start : file.start_offset(statement)]
    body_indentation = _body_indentation(function)
    if ("\t" in indentation + body_indentation) and indentation.strip(
        "\t"
    ) + body_indentation.strip("\t") != "":
        raise _refuse(
            InlineFunctionCodes.CALL_NOT_INLINABLE,
            "The call or the function is indented with a mix of tabs and spaces.",
            location,
        )
    is_in_class = _is_inside_a_class(context, file, statement)
    if is_in_class:
        _check_no_private_names(function)
    values = _values_by_parameter(context, function, call, location)
    reused = _reused_parameters(
        context, function, file, caller, call, values, new_local_names
    )
    new_names = {
        name: _name_in_caller(name, new_local_names)
        for name, symbol in function.local_symbols.items()
        if symbol not in reused
    }
    already_assigned = {
        name
        for name, value, value_file in values
        if value_file is file
        and isinstance(value, ast.Name)
        and value.id == new_names.get(name)
        and _is_bound_variable_of(context, file, caller, value)
    }
    """Parameters that get the caller's variable whose name they have."""
    _check_names_can_be_used_in_caller(
        function,
        NamesInCaller(context, file, caller, statement, call),
        new_names,
        [value for value in values if value[0] not in already_assigned],
        location,
    )
    _check_globals_resolve_the_same(context, function, file, caller, location)
    introduced = [
        Symbol(SymbolKind.BINDING, file.module_key, caller.path, name)
        for name in new_names.values()
    ]
    for _, description, where in find_access_by_spelling(context, introduced):
        raise _refuse(
            InlineFunctionCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see the variables that inlining adds to the caller.",
            where,
        )
    assignments = []
    for name, value, value_file in values:
        symbol = function.local_symbols.get(name)
        if symbol in reused or name in already_assigned:
            continue
        value_occurrences = [
            o
            for o in context.bindings.occurrences_in_file(value_file.path)
            if _is_inside(value_file, value, o)
        ]
        if value_file is not file:
            value_occurrences = []
        assignments.append(
            _Assignment(new_names[name], value, value_file, value_occurrences)
        )
    newline = newline_of(file.text)
    lines = [
        f"{indentation}{a.name} = {_assignment_value_text(a.value_file, a.value)}{newline}"
        for a in assignments
    ]
    renames = _renamed_spans(function, new_names)
    body_text = _reindented_body(function, renames, indentation, newline)
    if statement is _first_statement_of(caller.node) and _would_become_docstring(
        assignments, function, statement, call
    ):
        raise _refuse(
            InlineFunctionCodes.CALL_NOT_INLINABLE,
            "The first inlined statement would be a string at the start of the caller, which makes it a docstring.",
            location,
        )
    returned_text = _text_with_renames(function.file, function.returned, renames)
    replacement = _replacement_text(
        function.returned,
        returned_text,
        statement,
        file,
        call,
        context.parents.of(file, call),
    )
    return _CallPlan(
        file,
        call,
        statement,
        caller,
        indentation,
        assignments,
        new_names,
        reused,
        "".join(lines) + body_text,
        replacement,
        statement_goes_away=bool(lines or body_text)
        and isinstance(statement, ast.Assign)
        and statement.value is call
        and isinstance(function.returned, ast.Name)
        and [target.id for target in statement.targets if isinstance(target, ast.Name)]
        == [replacement]
        and len(statement.targets) == 1,
    )


def _first_statement_of(
    function_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> ast.stmt:
    return function_node.body[0]


def _would_become_docstring(
    assignments: list[_Assignment],
    function: _Function,
    statement: ast.stmt,
    call: ast.Call,
) -> bool:
    if assignments:
        return False
    if function.statements_before_return:
        return _is_string_statement(function.statements_before_return[0])
    returned = function.returned
    return (
        isinstance(statement, ast.Expr)
        and statement.value is call
        and isinstance(returned, ast.Constant)
        and isinstance(returned.value, str)
    )


def _statement_that_evaluates_the_call_first(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> ast.stmt:
    location = file.location_of_node(call)
    node: ast.AST = call
    parent = context.parents.of(file, node)
    while not isinstance(parent, ast.stmt):
        if parent is None or not _is_evaluated_first_in(parent, node):
            raise _refuse(
                InlineFunctionCodes.CALL_NOT_INLINABLE,
                "Something in the statement may be evaluated before the call, or the call may not run, so running "
                "the body before the statement would change the order.",
                location,
                "Assign the call to a new variable in a statement of its own first (Extract Variable).",
            )
        node, parent = parent, context.parents.of(file, parent)
    statement = parent
    head = (
        (
            isinstance(statement, (ast.Return, ast.Expr, ast.Assign))
            and statement.value is node
        )
        or (
            isinstance(statement, ast.If)
            and statement.test is node
            and not _is_elif(context, file, statement)
        )
        or (isinstance(statement, ast.For) and statement.iter is node)
    )
    if not head:
        raise _refuse(
            InlineFunctionCodes.CALL_NOT_INLINABLE,
            "The call is not evaluated first in a return, an expression statement, an assignment, an if (not elif), "
            "or a for loop's iterable.",
            location,
            "Assign the call to a new variable in a statement of its own first (Extract Variable).",
        )
    return statement


def _is_evaluated_first_in(parent: ast.AST, child: ast.AST) -> bool:
    if isinstance(parent, ast.BinOp):
        return parent.left is child
    if isinstance(parent, ast.BoolOp):
        return parent.values[0] is child
    if isinstance(parent, ast.Compare):
        return parent.left is child
    if isinstance(parent, ast.UnaryOp):
        return parent.operand is child
    if isinstance(parent, (ast.Attribute, ast.Subscript)):
        return parent.value is child and isinstance(parent.ctx, ast.Load)
    if isinstance(parent, ast.Call):
        return parent.func is child
    if isinstance(parent, ast.IfExp):
        return parent.test is child
    if isinstance(parent, (ast.Tuple, ast.List)):
        return (
            bool(parent.elts)
            and parent.elts[0] is child
            and isinstance(parent.ctx, ast.Load)
        )
    return False


def _is_elif(context: AnalyzedWorkspace, file: SourceFile, statement: ast.If) -> bool:
    parent = context.parents.of(file, statement)
    is_only_else = isinstance(parent, ast.If) and parent.orelse == [statement]
    return is_only_else and file.text.startswith("elif", file.start_offset(statement))


def _is_inside_a_class(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    ancestor = context.parents.of(file, node)
    while ancestor is not None:
        if isinstance(ancestor, ast.ClassDef):
            return True
        ancestor = context.parents.of(file, ancestor)
    return False


def _check_no_private_names(function: _Function) -> None:
    for statement in [*function.statements_before_return, function.returned]:
        for node in ast.walk(statement):
            for name in (
                getattr(node, "id", None),
                getattr(node, "attr", None),
                getattr(node, "arg", None),
            ):
                if (
                    isinstance(name, str)
                    and name.startswith("__")
                    and not name.endswith("__")
                ):
                    raise _refuse(
                        InlineFunctionCodes.CALL_NOT_INLINABLE,
                        f"The body uses the private name {name}, which a class around the call would mangle.",
                        function.file.location_of_node(node),
                    )


def _check_call_is_after_binding(
    context: AnalyzedWorkspace, function: _Function, occurrence: Occurrence
) -> None:
    """The call's name must be bound whenever the call runs, or the original raises NameError where the inlined code
    would not.

    The name is bound by the def, or by a `from module import name` in the caller's module, at module level.
    Before that statement runs, nothing that could call the caller may run: only statements before the module's first
    def or class, and after it only inert ones (imports of modules outside the workspace, constants, and plain defs).
    """
    bindings = context.bindings
    file = context.file(occurrence.file)
    where = file.location_of_offsets(occurrence.start_offset, occurrence.end_offset)
    if occurrence.symbol == function.symbol:
        binding_statement: ast.stmt = function.node
    else:
        alias_bindings = bindings.binding_occurrences_of(occurrence.symbol)
        chain = bindings.alias_chain(occurrence.symbol)
        statement = None
        if (
            len(alias_bindings) == 1
            and alias_bindings[0].role is OccurrenceRole.IMPORT_BINDING
        ):
            statement = context.parents.of(file, alias_bindings[0].node)
        is_deleted = any(
            o.role is OccurrenceRole.DELETE
            for o in bindings.occurrences_of(occurrence.symbol)
        )
        if (
            not occurrence.symbol.is_module_global
            or len(chain) != 2
            or not isinstance(statement, ast.ImportFrom)
            or not isinstance(context.parents.of(file, statement), ast.Module)
            or is_deleted
            or global_may_be_rebound(context, occurrence.symbol)
        ):
            raise _refuse(
                InlineFunctionCodes.FUNCTION_MAY_BE_UNBOUND,
                "The call's name is not bound once, by a from-import of the function's own module at module level.",
                where,
            )
        for _, description, dynamic_where in find_access_by_spelling(
            context, [occurrence.symbol]
        ):
            raise _refuse(
                InlineFunctionCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may use {occurrence.source_name} by its spelling.",
                dynamic_where,
            )
        binding_statement = statement
    module_body = file.tree.body
    seen_definition = False
    for statement in module_body[: module_body.index(binding_statement)]:
        seen_definition = seen_definition or any(
            isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
            )
            for node in ast.walk(statement)
        )
        if seen_definition and not _is_inert(context, statement):
            raise _refuse(
                InlineFunctionCodes.FUNCTION_MAY_BE_UNBOUND,
                f"Code before the statement that binds {occurrence.source_name} may run the caller, when a call "
                "would raise NameError.",
                file.location_of_node(statement),
            )


def _is_inert(context: AnalyzedWorkspace, statement: ast.stmt) -> bool:
    """Whether the module-level statement cannot run code of the workspace."""
    if isinstance(statement, ast.Pass) or _is_string_statement(statement):
        return True
    if isinstance(statement, ast.ImportFrom):
        return statement.module == "__future__" or (
            statement.level == 0
            and not _is_workspace_module(context, statement.module or "")
        )
    if isinstance(statement, ast.Import):
        return not any(
            _is_workspace_module(context, alias.name) for alias in statement.names
        )
    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
        return _only_names_and_constants(statement)
    if isinstance(statement, ast.FunctionDef) and not statement.decorator_list:
        arguments = statement.args
        evaluated = [
            *arguments.defaults,
            *(d for d in arguments.kw_defaults if d is not None),
        ]
        if not context.workspace.target.evaluates_annotations_lazily:
            every = [
                *arguments.posonlyargs,
                *arguments.args,
                *arguments.kwonlyargs,
                arguments.vararg,
                arguments.kwarg,
            ]
            evaluated += [
                a.annotation
                for a in every
                if a is not None and a.annotation is not None
            ]
            if statement.returns is not None:
                evaluated.append(statement.returns)
        return all(_only_names_and_constants(node) for node in evaluated)
    return False


def _is_workspace_module(context: AnalyzedWorkspace, name: str) -> bool:
    top = name.split(".", maxsplit=1)[0]
    return any(
        module == top or module.startswith(top + ".")
        for module in context.workspace.modules
    )


def _only_names_and_constants(node: ast.AST) -> bool:
    allowed = (
        ast.Name,
        ast.Constant,
        ast.Tuple,
        ast.expr_context,
        ast.Assign,
        ast.AnnAssign,
    )
    return all(isinstance(child, allowed) for child in ast.walk(node))


def _body_indentation(function: _Function) -> str:
    if not function.statements_before_return:
        return ""
    file = function.file
    first = function.statements_before_return[0]
    start = file.start_offset(first)
    return file.text[
        file.line_start_offset(file.position_of_offset(start).line) : start
    ]


def _values_by_parameter(
    context: AnalyzedWorkspace, function: _Function, call: ast.Call, location: Location
) -> list[tuple[str, ast.expr, SourceFile]]:
    """Each parameter with the argument or default it gets, in the order the call evaluates them."""
    file = context.file(location.file)
    arguments = function.node.args
    positional = [*arguments.posonlyargs, *arguments.args]
    positional_only = {a.arg for a in arguments.posonlyargs}
    defaults = dict(
        zip(
            [a.arg for a in positional][len(positional) - len(arguments.defaults) :],
            arguments.defaults,
        )
    )
    defaults.update(
        {
            a.arg: d
            for a, d in zip(arguments.kwonlyargs, arguments.kw_defaults)
            if d is not None
        }
    )

    def refuse(message: str) -> RefusalError:
        return _refuse(InlineFunctionCodes.CALL_NOT_INLINABLE, message, location)

    if any(isinstance(argument, ast.Starred) for argument in call.args) or any(
        k.arg is None for k in call.keywords
    ):
        raise refuse("The call unpacks arguments with * or **.")
    if len(call.args) > len(positional):
        raise refuse(
            "The call passes more positional arguments than the function takes."
        )
    supplied: dict[str, ast.expr] = {}
    for parameter, argument in zip(positional, call.args):
        supplied[parameter.arg] = argument
    for keyword_argument in call.keywords:
        name = keyword_argument.arg
        if (
            name not in function.parameter_names
            or name in positional_only
            or name in supplied
        ):
            raise refuse(
                f"The call's keyword argument {name} does not match one parameter."
            )
        supplied[name] = keyword_argument.value
    values = sorted(
        ((name, value, file) for name, value in supplied.items()),
        key=lambda v: file.start_offset(v[1]),
    )
    for name in function.parameter_names:
        if name in supplied:
            continue
        if name not in defaults:
            raise refuse(f"The call passes nothing for the parameter {name}.")
        default = defaults[name]
        if not is_immutable_literal(default):
            raise _refuse(
                InlineFunctionCodes.DEFAULT_NOT_COPYABLE,
                f"The call uses the default of {name}, which is evaluated once, when the def runs; copying it could "
                "give another object.",
                function.file.location_of_node(default),
                f"Pass {name} explicitly in the call.",
            )
        values.append((name, default, function.file))
    return values


def _is_bound_variable_of(
    context: AnalyzedWorkspace, file: SourceFile, caller: Scope, name: ast.Name
) -> bool:
    """Whether the name is a variable of the caller that certainly has a value there."""
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(name)
    return (
        len(occurrences) == 1
        and occurrences[0].symbol.scope == caller.path
        and IndependentExpressions(context).is_stable_name(file, name)
    )


def _reused_parameters(
    context: AnalyzedWorkspace,
    function: _Function,
    file: SourceFile,
    caller: Scope,
    call: ast.Call,
    values: list[tuple[str, ast.expr, SourceFile]],
    new_local_names: Mapping[str, str],
) -> dict[Symbol, Occurrence]:
    """Parameters passed the caller's own parameter of the same name, which the body can use as it is.

    The caller's variable must be bound for the whole call (a parameter never deleted or bound by except), and nothing
    may assign it while the call runs: not the body, not another argument, and not a nested function.
    """
    bindings = context.bindings
    module = bindings.module_of_file(file.path)
    call_start, call_end = file.start_offset(call), file.end_offset(call)
    reused = {}
    for name, value, value_file in values:
        if (
            value_file is not file
            or not isinstance(value, ast.Name)
            or value.id != name
            or name in new_local_names
        ):
            continue
        occurrences = module.occurrences_of_node(value)
        if len(occurrences) != 1 or occurrences[0].symbol.scope != caller.path:
            continue
        caller_symbol = occurrences[0].symbol
        caller_bindings = bindings.binding_occurrences_of(caller_symbol)
        roles = {o.role for o in caller_bindings}
        is_deleted = any(
            o.role is OccurrenceRole.DELETE
            for o in bindings.occurrences_of(caller_symbol)
        )
        is_assigned_by_another_scope = any(
            o.scope is not caller for o in caller_bindings
        )
        is_assigned_during_call = any(
            call_start <= o.start_offset < call_end for o in caller_bindings
        )
        parameter = function.local_symbols[name]
        body_assigns_parameter = any(
            o.symbol == parameter and o.role in BINDING_ROLES | {OccurrenceRole.DELETE}
            for o in function.body_occurrences
        )
        if (
            roles
            <= {
                OccurrenceRole.PARAMETER,
                OccurrenceRole.WRITE,
                OccurrenceRole.AUGMENTED_WRITE,
            }
            and (
                OccurrenceRole.PARAMETER in roles
                or _is_bound_variable_of(context, file, caller, value)
            )
            and not is_deleted
            and not is_assigned_by_another_scope
            and not is_assigned_during_call
            and not body_assigns_parameter
        ):
            reused[parameter] = occurrences[0]
    return reused


def _check_names_can_be_used_in_caller(
    function: _Function,
    names: NamesInCaller,
    new_names: dict[str, str],
    values: list[tuple[str, ast.expr, SourceFile]],
    location: Location,
) -> None:
    used_by_body = {
        o.symbol.name
        for o in function.body_occurrences
        if not function.is_internal(o) and o.role in _NAME_ROLES
    }
    for old, new in new_names.items():
        if new in used_by_body:
            raise _refuse(
                InlineFunctionCodes.LOCAL_NAME_TAKEN,
                f"The body uses the global {new}, which the function's local {old} would hide.",
                location,
                f"Give the local another name with newLocalNames (--new-local-name {old}=NEW).",
            )
        why = names.why_not_assignable(new)
        if why is None and _is_assigned_before_an_argument_reads_it(
            names, old, new, values
        ):
            why = "reads its variable in a later argument of the call"
        if why is not None:
            raise _refuse(
                InlineFunctionCodes.LOCAL_NAME_TAKEN,
                f"The caller {names.caller.display_name} already uses the name {new}, which the function's local {old} "
                f"would become, and {why}.",
                location,
                f"Give the local another name with newLocalNames (--new-local-name {old}=NEW).",
            )


def _is_assigned_before_an_argument_reads_it(
    names: NamesInCaller,
    parameter: str,
    new_name: str,
    values: list[tuple[str, ast.expr, SourceFile]],
) -> bool:
    """`f(b, a)` for parameters `a, b` would become `a = b` and `b = a`, which reads the new `a`."""
    order = [name for name, _, _ in values]
    if parameter not in order:
        return False
    variable = Symbol(
        SymbolKind.BINDING, names.file.module_key, names.caller.path, new_name
    )
    return any(
        value_file is names.file
        and is_read_by(names.context, names.file, variable, value)
        for _, value, value_file in values[order.index(parameter) + 1 :]
    )


def _check_globals_resolve_the_same(
    context: AnalyzedWorkspace,
    function: _Function,
    file: SourceFile,
    caller: Scope,
    location: Location,
) -> None:
    """Each name that the body looks up as a global or builtin must find the same thing at the call."""
    caller_module = context.bindings.module_of_file(file.path)
    is_other_module = file.path != function.file.path
    caller_has_star_import = any(
        use.kind == "star-import" and use.file == file.path
        for use in context.bindings.dynamic_name_uses()
    )
    for occurrence in function.body_occurrences:
        if function.is_internal(occurrence) or occurrence.role not in _NAME_ROLES:
            continue
        name = occurrence.symbol.name
        where = function.file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        for scope in (caller, *caller.enclosing_scopes()):
            is_variable_of_scope = (
                name in scope.bound_names and name not in scope.explicitly_global
            )
            if (
                scope.kind not in (ScopeKind.MODULE, ScopeKind.CLASS)
                and is_variable_of_scope
            ):
                raise _refuse(
                    InlineFunctionCodes.GLOBAL_RESOLVES_DIFFERENTLY,
                    f"The body uses the global {name}, but at the call {name} is a variable of {scope.display_name}.",
                    where,
                )
        if is_other_module:
            looks_up_builtins = occurrence.symbol.kind in (
                SymbolKind.BUILTIN,
                SymbolKind.UNRESOLVED_NAME,
            )
            is_dunder = name.startswith("__") and name.endswith("__")
            is_shadowed = (
                name in caller_module.module_level_names or caller_has_star_import
            )
            for module_file in (function.file, file) if looks_up_builtins else ():
                hidden = why_builtin_may_be_hidden_in(context, module_file, name)
                if hidden is not None:
                    raise _refuse(
                        InlineFunctionCodes.GLOBAL_RESOLVES_DIFFERENTLY,
                        f"The body uses {name}, which a global of {module_file.path} may hide: {hidden[0]}.",
                        hidden[1] or where,
                    )
            if not looks_up_builtins or is_dunder or is_shadowed:
                raise _refuse(
                    InlineFunctionCodes.GLOBAL_RESOLVES_DIFFERENTLY,
                    f"The body uses {name} from the globals of {function.file.module_key}, and the call is in "
                    f"{file.module_key}, where {name} is looked up in other globals.",
                    where,
                )


def _renamed_spans(
    function: _Function, new_names: dict[str, str]
) -> dict[int, tuple[int, str]]:
    """The end offset and new spelling, by start offset in the function's file, of each occurrence of a renamed local."""
    renames = {}
    for occurrence in function.body_occurrences:
        if (
            not function.is_internal(occurrence)
            or occurrence.symbol.scope != function.scope_path
        ):
            continue
        new = new_names.get(occurrence.symbol.name)
        if new is None or new == occurrence.symbol.name:
            continue
        if not isinstance(occurrence.node, ast.Name):
            raise _refuse(
                InlineFunctionCodes.INVALID_LOCAL_NAME,
                f"{occurrence.symbol.name} is bound by an import, an except clause, or a pattern, which inlining "
                "does not rename.",
                function.file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )
        renames[occurrence.start_offset] = (occurrence.end_offset, new)
    for statement in [*function.statements_before_return, function.returned]:
        for node in ast.walk(statement):
            if isinstance(node, _STRING_WITH_SOURCE_TEXT_NODES):
                start, end = (
                    function.file.start_offset(node),
                    function.file.end_offset(node),
                )
                if any(start <= offset < end for offset in renames):
                    raise _refuse(
                        InlineFunctionCodes.INVALID_LOCAL_NAME,
                        "A renamed local is in an f-string or template string, whose text the program may see.",
                        function.file.location_of_node(node),
                    )
    return renames


def _text_with_renames(
    file: SourceFile, node: ast.AST, renames: dict[int, tuple[int, str]]
) -> str:
    return _range_with_renames(
        file, file.start_offset(node), file.end_offset(node), renames
    )


def _range_with_renames(
    file: SourceFile, start: int, end: int, renames: dict[int, tuple[int, str]]
) -> str:
    pieces = []
    cursor = start
    for offset in sorted(o for o in renames if start <= o < end):
        rename_end, new = renames[offset]
        pieces.append(file.text[cursor:offset])
        pieces.append(new)
        cursor = rename_end
    pieces.append(file.text[cursor:end])
    return "".join(pieces)


def _copied_statements_range(function: _Function) -> tuple[int, int] | None:
    """The offsets of the lines that inlining copies before the call: the statements before the return, with the
    comment lines above them and between them; None when there are none.
    """
    if not function.statements_before_return:
        return None
    file = function.file
    first_line = file.position_of_offset(
        file.start_offset(function.statements_before_return[0])
    ).line
    while first_line > 1 and _is_comment_line(file, first_line - 1):
        first_line -= 1
    return_line = file.position_of_offset(
        file.start_offset(function.node.body[-1])
    ).line
    return file.line_start_offset(first_line), file.line_start_offset(return_line)


def _reindented_body(
    function: _Function,
    renames: dict[int, tuple[int, str]],
    indentation: str,
    newline: str,
) -> str:
    copied = _copied_statements_range(function)
    if copied is None:
        return ""
    file = function.file
    start, end = copied
    first_line = file.position_of_offset(start).line
    text = _range_with_renames(file, start, end, renames)
    body_indentation = _body_indentation(function)
    untouchable = string_continuation_lines(file.text)
    lines = []
    for number, line in enumerate(io.StringIO(text, newline=""), first_line):
        content = line.rstrip("\r\n")
        ending = newline if len(content) != len(line) else ""
        if number not in untouchable:
            if not content.strip():
                content = ""
            elif content.startswith(body_indentation):
                content = indentation + content[len(body_indentation) :]
            elif content.lstrip(" \t").startswith("#"):
                content = indentation + content.lstrip(" \t")
        lines.append(content + ending)
    return "".join(lines)


def _is_comment_line(file: SourceFile, line: int) -> bool:
    text = file.text[file.line_start_offset(line) : file.line_text_end_offset(line)]
    return text.lstrip(" \t").startswith("#")


def _assignment_value_text(file: SourceFile, value: ast.expr) -> str:
    text = file.text[file.start_offset(value) : file.end_offset(value)]
    needs_parentheses = isinstance(
        value, (newer_syntax.NamedExpr, ast.Yield, ast.YieldFrom, ast.GeneratorExp)
    ) or _spans_lines(text)
    if needs_parentheses and not is_fully_parenthesized(text):
        return f"({text})"
    return text


def _spans_lines(text: str) -> bool:
    return "\n" in text or "\r" in text


def _replacement_text(
    returned: ast.expr,
    text: str,
    statement: ast.stmt,
    file: SourceFile,
    call: ast.Call,
    parent: ast.AST | None,
) -> str:
    is_whole_value = (
        (
            isinstance(statement, (ast.Return, ast.Expr, ast.Assign))
            and statement.value is call
        )
        or (isinstance(statement, ast.If) and statement.test is call)
        or (isinstance(statement, ast.For) and statement.iter is call)
    )
    if is_fully_parenthesized(text):
        return text
    if is_whole_value:
        is_tuple_in_if = isinstance(returned, ast.Tuple) and isinstance(
            statement, ast.If
        )
        if (
            isinstance(returned, newer_syntax.NamedExpr)
            or is_tuple_in_if
            or _spans_lines(text)
        ):
            return f"({text})"
        return text
    return parentheses.in_place_of(file, call, parent, returned, text)


def _edit_removing_definition(
    context: AnalyzedWorkspace, function: _Function
) -> TextEdit:
    """Deletes the def's lines and the blank lines after them, after checking that the def does nothing else."""
    node, file = function.node, function.file
    arguments = node.args
    defaults = [
        *arguments.defaults,
        *(d for d in arguments.kw_defaults if d is not None),
    ]
    every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    has_annotations = node.returns is not None or any(
        a.annotation is not None for a in every
    )
    annotations_are_lazy = context.workspace.target.evaluates_annotations_lazily or any(
        isinstance(s, ast.ImportFrom)
        and s.module == "__future__"
        and any(a.name == "annotations" for a in s.names)
        for s in file.tree.body
    )
    if not all(_is_literal(default) for default in defaults) or (
        has_annotations and not annotations_are_lazy
    ):
        raise _refuse(
            InlineFunctionCodes.FUNCTION_NOT_INLINABLE,
            "The def evaluates a default or an annotation that is not a literal, so deleting it could change behavior.",
            file.location_of_node(node),
            "Inline the calls one at a time, without inlineAll.",
        )
    _, end = lines_of_statement(file, node)
    start = start_including_comments_above(file, node)
    while end < len(file.text):
        line = file.position_of_offset(end).line
        next_start = (
            file.line_start_offset(line + 1)
            if line < file.line_count
            else len(file.text)
        )
        if file.text[end:next_start].strip():
            break
        end = next_start
    return context.workspace.edit(file.path, start, end, "")


def _warning_about_the_docstring(
    function: _Function,
) -> tuple[RefactoringWarning, ...]:
    first = function.node.body[0]
    if not _is_string_statement(first):
        return ()
    what = f"The docstring of {function.node.name}"
    return (comment_lost(what, function.file.location_of_node(first)),)


def _is_literal(value: ast.expr) -> bool:
    if isinstance(value, ast.Tuple):
        return all(_is_literal(element) for element in value.elts)
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, (ast.UAdd, ast.USub)):
        return isinstance(value.operand, ast.Constant)
    return isinstance(value, ast.Constant)


# Verification of each inlined call: the new statements have the syntax tree that the function's statements, with
# the parameters assigned first, would have in the caller, and every name in them binds to what it should.


@dataclass(frozen=True)
class _ExpectedSymbol:
    kind: SymbolKind
    module: str
    name: str
    scope: tuple[tuple[ScopeKind, int | None], ...]
    """Each scope's kind and start offset after the edits; None for a scope inside the edited text."""

    def matches(self, symbol: Symbol) -> bool:
        return (
            symbol.kind is self.kind
            and symbol.module == self.module
            and symbol.name == self.name
            and len(symbol.scope) == len(self.scope)
            and all(
                key.kind is kind and (offset is None or key.start_offset == offset)
                for key, (kind, offset) in zip(symbol.scope, self.scope)
            )
        )


def _verify_plan(
    workspace: Workspace,
    new_workspace: Workspace,
    edits: list[TextEdit],
    function: _Function,
    plan: _CallPlan,
) -> None:
    before = analyze_workspace(workspace)
    after = analyze_workspace(new_workspace)
    spans = workspace.edit_spans(edits)
    shifters = {path: OffsetShifter(file_spans) for path, file_spans in spans.items()}
    file = plan.file
    shifter = shifters[file.path]
    new_file = new_workspace.file(file.path)

    def shifted(symbol: Symbol) -> tuple[tuple[ScopeKind, int | None], ...]:
        module = before.modules.get(symbol.module)
        symbol_shifter = shifters.get(module.file.path) if module is not None else None
        keys = []
        for key in symbol.scope:
            offset = (
                symbol_shifter.shift(key.start_offset)
                if symbol_shifter is not None
                else key.start_offset
            )
            keys.append((key.kind, offset))
        return tuple(keys)

    caller_scope = shifted(
        Symbol(SymbolKind.BINDING, file.module_key, plan.caller.path, "")
    )

    def expected(occurrence: Occurrence) -> _ExpectedSymbol:
        symbol = occurrence.symbol
        if function.is_internal(occurrence):
            if symbol in plan.reused:
                caller_symbol = plan.reused[symbol].symbol
                return _ExpectedSymbol(
                    caller_symbol.kind,
                    caller_symbol.module,
                    caller_symbol.name,
                    shifted(caller_symbol),
                )
            tail = tuple(
                (key.kind, None) for key in symbol.scope[len(function.scope_path) :]
            )
            name = symbol.name if tail else plan.new_names[symbol.name]
            return _ExpectedSymbol(
                SymbolKind.BINDING, file.module_key, name, caller_scope + tail
            )
        return _ExpectedSymbol(symbol.kind, symbol.module, symbol.name, shifted(symbol))

    def caller_local(name: str) -> _ExpectedSymbol:
        return _ExpectedSymbol(SymbolKind.BINDING, file.module_key, name, caller_scope)

    line_start = file.line_start_offset(
        file.position_of_offset(file.start_offset(plan.statement)).line
    )
    insertion_expected: list[tuple[OccurrenceRole, _ExpectedSymbol]] = []
    for assignment in plan.assignments:
        insertion_expected.append((OccurrenceRole.WRITE, caller_local(assignment.name)))
        insertion_expected += _in_order(assignment.value_occurrences, expected)
    insertion_expected += _in_order(function.occurrences_before_return, expected)
    regions = [
        (
            plan.file.start_offset(plan.call),
            plan.file.end_offset(plan.call),
            _in_order(function.returned_occurrences, expected),
        )
    ]
    if plan.statement_goes_away:
        _, end = lines_of_statement(file, plan.statement)
        regions = [(line_start, end, insertion_expected)]
    elif plan.insertion:
        regions.append((line_start, line_start, insertion_expected))

    def bounds_after_the_edits(start: int, end: int) -> tuple[int, int]:
        index = next(
            i
            for i, span in enumerate(shifter.spans)
            if span.start_offset == start and span.end_offset == end
        )
        return shifter.new_span_bounds(index)

    for start, end, region_expected in regions:
        new_start, new_end = bounds_after_the_edits(start, end)
        actual = sorted(
            (
                o
                for o in after.occurrences_in_file(file.path)
                if new_start <= o.start_offset and o.end_offset <= new_end
            ),
            key=lambda o: (o.start_offset, o.role.value),
        )
        matches = len(actual) == len(region_expected) and all(
            o.role is role and not o.alternatives and symbol.matches(o.symbol)
            for o, (role, symbol) in zip(actual, region_expected)
        )
        if not matches:
            raise _refuse(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                f"{file.path}: a name in the inlined code at offset {start} does not bind as it did in the function.",
            )

    expected_statements = _expected_statements(function, plan)
    if plan.statement_goes_away:
        expected_statements.pop()
        [(start, end, _)] = regions
        actual_statements = _statements_within(
            new_file, *bounds_after_the_edits(start, end)
        )
    else:
        new_line_start = shifter.shift(line_start)
        assert new_line_start is not None  # no edit replaces the start of the line
        actual_statements = _statements_ending_with(
            new_file,
            new_line_start + len(plan.indentation),
            len(expected_statements),
        )
    if [_head_dump(s) for s in actual_statements] != [
        _head_dump(s) for s in expected_statements
    ]:
        raise _refuse(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            f"{file.path}: the inlined statements do not have the syntax of the function's statements.",
        )


def _in_order(
    occurrences: list[Occurrence],
    expected: Callable[[Occurrence], _ExpectedSymbol],
) -> list[tuple[OccurrenceRole, _ExpectedSymbol]]:
    ordered = sorted(occurrences, key=lambda o: (o.start_offset, o.role.value))
    return [(o.role, expected(o)) for o in ordered]


def _expected_statements(function: _Function, plan: _CallPlan) -> list[ast.stmt]:
    names_by_node = {}
    for occurrence in function.body_occurrences:
        if (
            function.is_internal(occurrence)
            and occurrence.symbol.scope == function.scope_path
        ):
            new = plan.new_names.get(occurrence.symbol.name)
            if new is not None and isinstance(occurrence.node, ast.Name):
                names_by_node[id(occurrence.node)] = new
    statements: list[ast.stmt] = [
        ast.Assign(
            targets=[ast.Name(id=a.name, ctx=ast.Store())], value=copy.deepcopy(a.value)
        )
        for a in plan.assignments
    ]
    statements += [
        _copy_with_names(s, names_by_node) for s in function.statements_before_return
    ]
    copies = MatchingNodes()
    statement = copies.add_copy_of(plan.statement)
    call_copy = copies.of(plan.call)
    returned = _copy_with_names(function.returned, names_by_node)
    for node in ast.walk(statement):
        for field_name, value in ast.iter_fields(node):
            if value is call_copy:
                setattr(node, field_name, returned)
            elif isinstance(value, list) and any(item is call_copy for item in value):
                setattr(
                    node,
                    field_name,
                    [returned if item is call_copy else item for item in value],
                )
    statements.append(statement)
    return statements


def _copy_with_names(node: _Node, names_by_node: dict[int, str]) -> _Node:
    duplicate = copy.deepcopy(node)
    for original, copied in zip(ast.walk(node), ast.walk(duplicate)):
        if id(original) in names_by_node:
            assert isinstance(copied, ast.Name)
            copied.id = names_by_node[id(original)]
    return duplicate


def _statements_within(file: SourceFile, start: int, end: int) -> list[ast.stmt]:
    """The outermost statements between the offsets."""
    found: list[ast.stmt] = []

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if (
                isinstance(child, ast.stmt)
                and start <= file.start_offset(child)
                and file.end_offset(child) <= end
            ):
                found.append(child)
            else:
                visit(child)

    visit(file.tree)
    return found


def _statements_ending_with(
    file: SourceFile, last_start: int, count: int
) -> list[ast.stmt]:
    """The statement that starts at the offset, and the statements before it in its block: count in all."""
    for node in ast.walk(file.tree):
        for _, value in ast.iter_fields(node):
            if isinstance(value, list):
                for index, child in enumerate(value):
                    if (
                        isinstance(child, ast.stmt)
                        and file.start_offset(child) == last_start
                    ):
                        return value[max(0, index + 1 - count) : index + 1]
    return []


def _head_dump(statement: ast.stmt) -> str:
    """The parts of a statement that inlining writes; the bodies of if and for statements are checked elsewhere."""
    if isinstance(statement, ast.If):
        return "If " + syntax_trees.dump(statement.test)
    if isinstance(statement, ast.For):
        return (
            "For "
            + syntax_trees.dump(statement.target)
            + syntax_trees.dump(statement.iter)
        )
    return syntax_trees.dump(statement)


def _add_inline_function_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--inline-all",
        action="store_true",
        help="inline every call of the function and delete its def",
    )
    command.add_argument(
        "--new-local-name",
        action="append",
        default=[],
        metavar="OLD=NEW",
        help="the name in the caller of a parameter or local of the function (repeatable)",
    )


def _inline_function_request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> InlineFunctionRequest:
    new_local_names = {}
    for pair in arguments.new_local_name:
        old, separator, new = pair.partition("=")
        if not separator:
            raise UsageError(f"{pair!r} is not OLD=NEW.")
        new_local_names[old] = new
    return InlineFunctionRequest(
        location.file,
        location.start,
        arguments.inline_all,
        new_local_names,
        location.selection_pattern,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="inline-function",
    help="replace a call of a function with its body",
    location_kind=AtCursor(),
    request_class=InlineFunctionRequest,
    run=inline_function,
    request_from_options=lambda location, options: InlineFunctionRequest(
        location.file,
        location.start,
        *inline_function_options_from(options),
        location.selection_pattern,
    ),
    add_command_line_options=_add_inline_function_options,
    request_from_command_line=_inline_function_request_from_command_line,
)
