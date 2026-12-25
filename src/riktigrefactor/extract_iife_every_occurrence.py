"""Extract IIFE with `allOccurrences`: one lambda, assigned to a new local, that every occurrence of an expression calls.

Each occurrence must be one that Extract IIFE accepts alone, so each call passes what its own lambda would have got. They
can share one, because it captures nothing, and nothing gets hold of it: every use of the local calls it.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, replace

from riktigrefactor import syntax_trees
from riktigrefactor.all_occurrences import (
    in_order_of_the_file,
    occurrences_in_scope,
    reasons_against_what_is_no_value,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.extract_iife import Extraction, Plan
from riktigrefactor.extract_iife import Selection as IifeSelection
from riktigrefactor.extract_variable import (
    ExtractVariableCodes,
    block_containing,
    check_a_local_can_stand_there,
    function_of_statement,
    statement_of,
)
from riktigrefactor.local_variables import DYNAMIC_ACCESS_POSSIBLE
from riktigrefactor.new_local_name import (
    check_name_is_unused_in_function,
    check_new_local_name,
)
from riktigrefactor.protocol import (
    ExtractIifeRequest,
    RefusalCodes,
    RefusalError,
    RefusalForSeveralReasons,
    Result,
    Success,
    TextEdit,
)
from riktigrefactor.selected_expression import SelectedExpression, selected_expression
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    ModuleBindings,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import newline_of
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


@dataclass(frozen=True)
class _Call:
    """One occurrence, and what Extract IIFE alone would make of it."""

    occurrence: SelectedExpression
    parameters: tuple[Symbol, ...]
    names: tuple[str, ...]
    new_text: str
    """The lambda in parentheses and its call."""
    function_offset: int
    function_text: str

    def text_that_calls(self, function_name: str) -> str:
        opening = self.new_text[: self.function_offset - 1]
        after = self.function_offset + len(self.function_text) + 1
        return f"{opening}{function_name}{self.new_text[after:]}"


class _ExtractionOfOccurrence(Extraction):
    """Extract IIFE of one expression, also where it is a whole statement, for which that makes a `def` otherwise."""

    call: _Call

    def __init__(self, occurrence: SelectedExpression, workspace: Workspace) -> None:
        file = occurrence.file
        where = file.location_of_offsets(occurrence.start, occurrence.end)
        super().__init__(
            ExtractIifeRequest(file.path, where.start, where.end), workspace
        )
        self.occurrence = occurrence
        self.start = self.region_end = self.end = 0
        self.selection = IifeSelection(
            self.file,
            self.parents,
            occurrence.start,
            occurrence.end,
            occurrence.expression,
            [],
        )
        self.start, self.end = occurrence.start, occurrence.end
        self.region_end = self.end
        self.is_statements = False

    def rewrite(self, plan: Plan) -> Result:
        new_text, offset, _, _ = self.generate(plan)
        names = tuple(self.spelling(symbol) for symbol in plan.parameters)
        end = new_text.rindex(f")({', '.join(names)})")
        self.call = _Call(
            self.occurrence,
            tuple(plan.parameters),
            names,
            new_text,
            offset,
            new_text[offset:end],
        )
        return super().rewrite(plan)


def extract_function_that_every_occurrence_calls(
    request: ExtractIifeRequest, workspace: Workspace
) -> Success:
    check_selection_pattern(request, workspace)
    name = request.new_name
    check_new_local_name(name)
    selected = selected_expression(request.file, request.start, request.end, workspace)
    file, parents = selected.file, selected.parents
    function = function_of_statement(
        file, parents, statement_of(parents, selected.expression)
    )
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    module = context.bindings.module_of_file(file.path)
    found = occurrences_in_scope(file, module, function.body, selected.expression)
    if not any(node is selected.expression for node in found.values):
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION,
            "The selection is not an expression whose value the function uses.",
            file.location_of_node(selected.expression),
        )
    reasons = reasons_against_what_is_no_value(
        file, ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED, found
    )
    calls = []
    for node in found.values:
        occurrence = replace(
            selected,
            start=file.start_offset(node),
            end=file.end_offset(node),
            expression=node,
        )
        try:
            check_a_local_can_stand_there(occurrence, function)
            extraction = _ExtractionOfOccurrence(occurrence, workspace)
            extraction.extract()
        except RefusalError as refusal:
            reasons.extend(refusal.to_reasons())
        else:
            calls.append(extraction.call)
    if reasons:
        raise RefusalForSeveralReasons(in_order_of_the_file(reasons))
    first = calls[0]
    if any(call.parameters != first.parameters for call in calls):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "Two occurrences read different variables.",
        )

    scope = module.scope_of(function)
    if scope is None:
        raise RefusalError(
            RefusalCodes.UNSUPPORTED_SCOPING,
            "The function's scope is not in the binding model.",
        )
    new_symbol = Symbol(SymbolKind.BINDING, file.module_key, scope.path, name)
    check_name_is_unused_in_function(file, function, name)
    for _, description, location in find_dynamic_access(context, [new_symbol]):
        raise RefusalError(
            DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see the new variable by its spelling.",
            location,
        )

    line_start, indentation = _place_for_the_function(file, parents, function, calls)
    value = first.function_text
    if "\n" in value or "\r" in value:
        value = f"({value})"
    definition = f"{indentation}{name} = {value}{newline_of(file.text)}"
    edits = [workspace.edit(file.path, line_start, line_start, definition)]
    for call in calls:
        start, end = call.occurrence.start, call.occurrence.end
        text = call.text_that_calls(name)
        if text.startswith(name) and ("a" + file.text[start - 1]).isidentifier():
            text = f" {text}"
        edits.append(workspace.edit(file.path, start, end, text))
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _check_only_the_function_is_shared(
        workspace, new_workspace, file, new_symbol, calls
    )
    _check_bindings(module, new_workspace, file, new_symbol, calls)
    return Success(workspace.root_text, tuple(edits), replaced_occurrences=len(calls))


def _place_for_the_function(
    file: SourceFile, parents: dict[int, ast.AST], function: ast.AST, calls: list[_Call]
) -> tuple[int, str]:
    """The start of the line of the statement to define it before, and its indentation.

    That is the statement with the first occurrence in the innermost block with all of them, or a statement around it
    where that one does not start its line or is an `elif`. Making a lambda has no effect, so it may be made when no
    occurrence runs.
    """
    last_end = calls[-1].occurrence.end
    node: ast.AST = calls[0].occurrence.expression
    while node is not function:
        if isinstance(node, ast.stmt):
            start = file.start_offset(node)
            line_start = file.line_start_offset(file.position_of_offset(start).line)
            indentation = file.text[line_start:start]
            if (
                file.end_offset(block_containing(parents, node)[-1]) >= last_end
                and not indentation.strip(" \t\f")
                and not file.text.startswith("elif", start)
            ):
                return line_start, indentation
        node = parents[id(node)]
    raise RefusalError(
        ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
        "No statement around the occurrences starts its line, so the new function has no place.",
        file.location_of_node(function),
    )


def _failed(why: str) -> RefusalError:
    return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, why)


def _check_only_the_function_is_shared(
    workspace: Workspace,
    new_workspace: Workspace,
    file: SourceFile,
    new_symbol: Symbol,
    calls: list[_Call],
) -> None:
    """With the lambda written at each call, the program is the one that Extract IIFE of each occurrence gives.

    The name may mean something else in other functions, so only the uses of the new variable count.
    """
    new_file = new_workspace.file(file.path)
    uses = {
        use.start_offset
        for use in analyze_workspace(new_workspace).occurrences_of(new_symbol)
    }

    def is_use(node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and new_file.start_offset(node) in uses

    separate: list[TextEdit] = [
        workspace.edit(
            file.path, call.occurrence.start, call.occurrence.end, call.new_text
        )
        for call in calls
    ]
    expected = syntax_trees.parse(workspace.apply_edits(separate)[file.path])
    definitions = []

    class LambdaAtEachCall(ast.NodeTransformer):
        def visit_Assign(self, node: ast.Assign) -> ast.AST | None:
            if is_use(node.targets[0]):
                definitions.append(node)
                return None
            return self.generic_visit(node)

        def visit_Call(self, node: ast.Call) -> ast.AST:
            self.generic_visit(node)
            if is_use(node.func):
                if len(definitions) != 1:
                    raise _failed("The new function is not defined before each call.")
                node.func = definitions[0].value
            return node

    actual = syntax_trees.parse(new_file.text)
    actual = LambdaAtEachCall().visit(actual)
    if not syntax_trees.is_same_code(actual, expected):
        raise _failed("The calls are not what separate lambdas would be.")


def _check_bindings(
    before: ModuleBindings,
    new_workspace: Workspace,
    file: SourceFile,
    new_symbol: Symbol,
    calls: list[_Call],
) -> None:
    """The new name is one local, written once and called at each occurrence with the variables that it had there."""
    bindings = analyze_workspace(new_workspace)
    after = bindings.module_of_file(file.path)
    uses = bindings.occurrences_of(new_symbol)
    roles = [use.role for use in uses]
    if (
        roles.count(OccurrenceRole.WRITE) != 1
        or roles.count(OccurrenceRole.READ) != len(calls)
        or len(roles) != 1 + len(calls)
        or any(use.alternatives for use in uses)
    ):
        raise _failed("The new function is not one local that each occurrence calls.")
    new_file = new_workspace.file(file.path)
    use_nodes = {id(use.node) for use in uses}
    parameters = calls[0].parameters
    function = None
    for node in ast.walk(new_file.tree):
        if isinstance(node, ast.Assign) and id(node.targets[0]) in use_nodes:
            function = node.value
        if isinstance(node, ast.Call) and id(node.func) in use_nodes:
            passed = tuple(_symbol_of(after, argument) for argument in node.args)
            if passed != parameters:
                raise _failed("A call does not pass the variables of the expression.")
    if not isinstance(function, ast.Lambda):
        raise _failed("The new function is not a lambda.")
    start, end = new_file.start_offset(function), new_file.end_offset(function)
    outer = {
        symbol
        for node in ast.walk(function.body)
        if isinstance(node, ast.Name)
        for symbol in [_symbol_of(after, node)]
        if not any(start <= key.start_offset < end for key in symbol.scope)
    }
    expression = calls[0].occurrence.expression
    was_outer = {
        _symbol_of(before, node)
        for node in ast.walk(expression)
        if isinstance(node, ast.Name)
    }
    if any(symbol.scope for symbol in outer) or not outer <= was_outer:
        raise _failed("The new function captures a variable.")


def _symbol_of(module: ModuleBindings, node: ast.AST) -> Symbol:
    occurrences = module.occurrences_of_node(node)
    if len(occurrences) != 1:
        raise _failed("A name in the new code has no single meaning.")
    return occurrences[0].symbol
