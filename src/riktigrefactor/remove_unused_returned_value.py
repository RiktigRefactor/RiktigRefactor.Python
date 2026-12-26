"""Remove Unused Returned Value: takes a value that no caller reads out of every `return` of a function and every call.

See docs/remove-unused-returned-value.md.
"""

from __future__ import annotations

import argparse
import ast
import copy
import re
from dataclasses import dataclass
from typing import Union

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.context_managers import lets_exceptions_through
from riktigrefactor.definite_assignment import AssignmentFlow, OccurrenceIndex
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.function_uses import annotation_only_reads_names
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.members_with_a_role import check_function_has_no_role
from riktigrefactor.names_set_from_outside import (
    _ROLES_THAT_UNBIND,
    why_name_may_not_be_the_builtin,
)
from riktigrefactor.own_scope import nodes_of_the_scope
from riktigrefactor.parentheses import is_the_same_without_parentheses
from riktigrefactor.plain_values import holds_only_plain_values
from riktigrefactor.protocol import (
    ALLOW_EARLIER_RELEASE_OPTION,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    RemoveUnusedReturnedValueRequest,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.rename import _all_calls_of_function_if_known, _WhyCallsAreNotTraced
from riktigrefactor.reorder_parameters import check_no_text_names, names_of_function
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class RemoveUnusedReturnedValueCodes:
    """The refusal codes of Remove Unused Returned Value (see refusal-codes.md)."""

    NOT_A_RETURNED_VALUE = "not-a-returned-value"
    RETURNS_NOT_SUPPORTED = "returns-not-supported"
    RETURNED_VALUE_NOT_REMOVABLE = "returned-value-not-removable"
    VALUE_END_MAY_MATTER = "value-end-may-matter"
    RETURNED_VALUE_IS_USED = "returned-value-is-used"
    CALLS_NOT_TRACED = "calls-not-traced"
    LAYOUT_NOT_SUPPORTED = "returned-value-layout-not-supported"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_Codes = RemoveUnusedReturnedValueCodes
EARLIER_RELEASE_WARNING = "earlier-release"
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_ListOfValues = Union[ast.Tuple, ast.List]
_SPACE = r"(?:\s|#[^\r\n]*[\r\n])*"
_A_COMMA = re.compile(rf"{_SPACE},{_SPACE}")


@dataclass(frozen=True)
class ReturnedValue:
    """A place in the tuples that a function returns."""

    file: SourceFile
    function: ast.FunctionDef
    symbol: Symbol
    index: int
    count: int


@dataclass(frozen=True)
class _Shorter:
    """A tuple, a list of targets, or an annotation `tuple[...]` that loses one element."""

    file: SourceFile
    whole: ast.expr
    """What the last element that is left takes the place of; the subscript, for an annotation."""
    elements: _ListOfValues


@experimental_refactoring
def remove_unused_returned_value(
    request: RemoveUnusedReturnedValueRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    file = workspace.file(request.file)
    value = returned_value_at(context, file, file.offset_of_position(request.position))
    location = value.file.location_of_node(value.function)
    if value.symbol.is_module_global:
        check_function_has_no_role(context, value.symbol, location)
    returns = _returns_of(context, value)
    warnings = _check_returned_value(context, value, returns, request)
    lists = [_Shorter(value.file, one, one) for one in returns]
    targets = _targets_of_calls(context, value)
    lists += targets
    warnings += _check_earlier_values_of_targets(context, value, targets, request)
    if value.function.returns is not None:
        lists.append(_annotation(context, value, value.function.returns))
    edits = sorted(
        (_edit(workspace, one, value.index) for one in lists),
        key=lambda edit: (edit.file, edit.start),
    )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _verify_trees(workspace, new_workspace, lists, value.index)
    return Success(
        workspace.root_text,
        tuple(edits),
        (
            *warnings,
            *warnings_about(
                context, value.symbol, "would still take the value that is gone"
            ),
        ),
    )


# ---- what the cursor is on ---------------------------------------------------------------------------------


def returned_value_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> ReturnedValue:
    """The value whose element in a `return`, or whose target at a call, holds the offset."""

    def index_in(elements: list[ast.expr]) -> int | None:
        return next(
            (
                index
                for index, element in enumerate(elements)
                if file.start_offset(element) <= offset <= file.end_offset(element)
            ),
            None,
        )

    for node in ast.walk(file.tree):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple):
            index = index_in(node.value.elts)
            function = _function_around(context, file, node)
            if index is not None and function is not None:
                return _value_of(context, file, function, index, len(node.value.elts))
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], (ast.Tuple, ast.List))
            and isinstance(node.value, ast.Call)
        ):
            index = index_in(node.targets[0].elts)
            found = _function_called(context, file, node.value.func)
            if index is not None and found is not None:
                return _value_of(context, *found, index, len(node.targets[0].elts))
    raise RefusalError(
        _Codes.NOT_A_RETURNED_VALUE,
        "The cursor is not on one of several values in a `return`, or on a variable that receives one, as `lead` in "
        "`lead, result = score()`, where the workspace defines the function.",
    )


def _function_around(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    parent = context.parents.of(file, node)
    while parent is not None and not isinstance(parent, _FUNCTIONS):
        parent = context.parents.of(file, parent)
    return parent


def _function_called(
    context: AnalyzedWorkspace, file: SourceFile, callee: ast.expr
) -> tuple[SourceFile, ast.FunctionDef | ast.AsyncFunctionDef] | None:
    bindings = context.bindings
    for occurrence in bindings.module_of_file(file.path).occurrences_of_node(callee):
        definitions = bindings.binding_occurrences_of(
            bindings.origin_of(occurrence.symbol)
        )
        if len(definitions) == 1 and isinstance(definitions[0].node, _FUNCTIONS):
            return context.file(definitions[0].file), definitions[0].node
    return None


def _value_of(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    index: int,
    count: int,
) -> ReturnedValue:
    symbol = next(
        occurrence.symbol
        for occurrence in context.bindings.module_of_file(
            file.path
        ).occurrences_of_node(function)
        if occurrence.role is OccurrenceRole.DEFINITION
    )
    return ReturnedValue(file, function, symbol, index, count)  # type: ignore[arg-type]


# ---- the function ------------------------------------------------------------------------------------------


def _returns_of(context: AnalyzedWorkspace, value: ReturnedValue) -> list[ast.Tuple]:
    file, function = value.file, value.function

    def not_supported(why: str, node: ast.AST) -> RefusalError:
        return RefusalError(
            _Codes.RETURNS_NOT_SUPPORTED, why, file.location_of_node(node)
        )

    if isinstance(function, ast.AsyncFunctionDef):
        raise not_supported("The function is async.", function)
    own_nodes = list(nodes_of_the_scope(function.body))
    returns = []
    for node in own_nodes:
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            raise not_supported(
                "The function is a generator, whose result is not that of its return.",
                node,
            )
        if isinstance(node, ast.Return):
            if (
                not isinstance(node.value, ast.Tuple)
                or len(node.value.elts) != value.count
                or any(isinstance(item, ast.Starred) for item in node.value.elts)
            ):
                raise not_supported(
                    f"This return does not give {value.count} values that are written out, as another place does.",
                    node,
                )
            returns.append(node.value)
    if value.count < 2:
        raise not_supported("The function returns a tuple of one value.", function)
    module = context.bindings.module_of_file(file.path)
    flow = AssignmentFlow(
        context,
        file,
        module,
        OccurrenceIndex(module.occurrences),
        module.existing_scope_of(function).path,
        constant_conditions_decide=True,
        lets_exceptions_through=lambda statement: lets_exceptions_through(
            context, file, statement
        ),
    )
    if value.count > 2:
        return returns  # taking None apart raises the same error, for two targets as for three
    if flow.block(function.body, frozenset()) is not None or any(
        isinstance(node, (ast.Break, ast.Continue))
        for statement in own_nodes
        for final in getattr(statement, "finalbody", [])
        for node in ast.walk(final)
    ):
        raise not_supported(
            "The end of the function may be reached without a return, where it gives None.",
            function,
        )
    return returns


def _check_returned_value(
    context: AnalyzedWorkspace,
    value: ReturnedValue,
    returns: list[ast.Tuple],
    request: RemoveUnusedReturnedValueRequest,
) -> list[RefactoringWarning]:
    """Reading what the `return` no longer mentions does nothing, and neither does its end."""
    file = value.file
    warnings: list[RefactoringWarning] = []
    for one in returns:
        item = one.elts[value.index]
        location = file.location_of_node(item)
        if is_immutable_literal(item):
            continue
        variable = _variable_that_is_certainly_assigned(context, value, item)
        if variable is None:
            raise RefusalError(
                _Codes.RETURNED_VALUE_NOT_REMOVABLE,
                "This value is not a literal, or a variable of the function that is certainly assigned here, so "
                "evaluating it may do something.",
                location,
                "Assign it to a variable first, with Extract Variable.",
            )
        if holds_only_plain_values(context, file, variable):
            continue
        if not request.allow_earlier_release:
            raise RefusalError(
                _Codes.VALUE_END_MAY_MATTER,
                f"{variable.name} may hold an object that does something when it is freed, as a TemporaryDirectory "
                "deletes its files, and a caller's variable keeps it until the caller ends.",
                location,
                "If nothing depends on that, as for a number, set the option "
                f"{ALLOW_EARLIER_RELEASE_OPTION}.",
            )
        if not warnings:
            warnings.append(
                RefactoringWarning(
                    EARLIER_RELEASE_WARNING,
                    f"The value of {variable.name} is now freed when the function returns, not when the caller ends; "
                    "the program can behave differently if that does something.",
                    location,
                )
            )
    return warnings


def _variable_that_is_certainly_assigned(
    context: AnalyzedWorkspace, value: ReturnedValue, item: ast.expr
) -> Symbol | None:
    if not isinstance(item, ast.Name):
        return None
    module = context.bindings.module_of_file(value.file.path)
    path = module.existing_scope_of(value.function).path
    occurrences = module.occurrences_of_node(item)
    if (
        len(occurrences) != 1
        or occurrences[0].alternatives
        or occurrences[0].symbol.scope != path
    ):
        return None
    variable = occurrences[0].symbol
    parameters = frozenset(
        occurrence.symbol
        for occurrence in module.occurrences
        if occurrence.role is OccurrenceRole.PARAMETER
        and occurrence.symbol.scope == path
    )
    flow = AssignmentFlow(
        context, value.file, module, OccurrenceIndex(module.occurrences), path
    )
    flow.block(value.function.body, parameters)
    is_deleted_elsewhere = any(
        occurrence.role in _ROLES_THAT_UNBIND and occurrence.scope.path != path
        for occurrence in context.bindings.occurrences_of(variable)
    )
    if variable in flow.exposed or is_deleted_elsewhere:
        return None
    return variable


def _annotation(
    context: AnalyzedWorkspace, value: ReturnedValue, annotation: ast.expr
) -> _Shorter:
    name = getattr(annotation, "value", None)
    index = getattr(annotation, "slice", None)
    if (
        not isinstance(annotation, ast.Subscript)
        or getattr(name, "attr", getattr(name, "id", None)) not in ("tuple", "Tuple")
        or not isinstance(index, ast.Tuple)
        or len(index.elts) != value.count
        or any(
            isinstance(item, ast.Starred)
            or (isinstance(item, ast.Constant) and item.value is Ellipsis)
            for item in index.elts
        )
        or not annotation_only_reads_names(context, value.file, annotation)
    ):
        raise RefusalError(
            _Codes.RETURNS_NOT_SUPPORTED,
            "The return annotation is not `tuple[...]` or `Tuple[...]` with one known type for each value.",
            value.file.location_of_node(annotation),
        )
    return _Shorter(value.file, annotation, index)


# ---- the calls ---------------------------------------------------------------------------------------------


def _targets_of_calls(
    context: AnalyzedWorkspace, value: ReturnedValue
) -> list[_Shorter]:
    calls = _all_calls_of_function_if_known(context, value.function)
    if isinstance(calls, _WhyCallsAreNotTraced):
        raise RefusalError(
            _Codes.CALLS_NOT_TRACED,
            f"Not every call of {value.function.name} can be found, because {calls.description}.",
            calls.location or value.file.location_of_node(value.function),
        )
    check_no_text_names(
        context, value.function.name, names_of_function(context, value.symbol)
    )
    found = []
    for file, call in calls:
        statement = context.parents.of(file, call)
        if isinstance(statement, ast.Expr):
            continue
        targets = statement.targets if isinstance(statement, ast.Assign) else []
        if (
            len(targets) != 1
            or not isinstance(targets[0], (ast.Tuple, ast.List))
            or len(targets[0].elts) != value.count
            or any(isinstance(item, ast.Starred) for item in targets[0].elts)
        ):
            raise RefusalError(
                _Codes.RETURNED_VALUE_IS_USED,
                f"This call does not assign its result to {value.count} targets, or leave it, so its values may be used.",
                file.location_of_node(call),
            )
        _check_target_is_unread(context, file, targets[0].elts[value.index])
        found.append(_Shorter(file, targets[0], targets[0]))
    return found


def _check_earlier_values_of_targets(
    context: AnalyzedWorkspace,
    value: ReturnedValue,
    targets: list[_Shorter],
    request: RemoveUnusedReturnedValueRequest,
) -> list[RefactoringWarning]:
    """The assignment that goes away may be what frees an object that the variable held before, as `_` often does."""
    removed = [(one.file, one.elements.elts[value.index]) for one in targets]
    for file, target in removed:
        [occurrence] = context.bindings.module_of_file(file.path).occurrences_of_node(
            target
        )
        skipped = {id(other) for _, other in removed}
        if not _is_in_a_loop(context, file, target):
            skipped |= {
                id(other.node)
                for other in context.bindings.binding_occurrences_of(occurrence.symbol)
                if other.start_offset > occurrence.start_offset
            }
        skipped |= {
            id(other.node)
            for other in context.bindings.binding_occurrences_of(occurrence.symbol)
            if _counts_a_loop(context, file, other.node)
        }
        if holds_only_plain_values(context, file, occurrence.symbol, skipped):
            continue
        name, location = occurrence.source_name, file.location_of_node(target)
        if not request.allow_earlier_release:
            raise RefusalError(
                _Codes.VALUE_END_MAY_MATTER,
                f"{name} may hold another object before this, which the assignment frees, as a TemporaryDirectory that "
                "then deletes its files; without the assignment it lives until the caller ends.",
                location,
                f"Give this variable a name of its own first, with Split Variable, or set the option {ALLOW_EARLIER_RELEASE_OPTION} "
                "if nothing depends on that.",
            )
        return [
            RefactoringWarning(
                EARLIER_RELEASE_WARNING,
                f"What {name} held before is now freed when the caller ends, not here; the program can behave differently "
                "if that does something.",
                location,
            )
        ]
    return []


def _counts_a_loop(
    context: AnalyzedWorkspace, file: SourceFile, target: ast.AST
) -> bool:
    """`_` in `for _ in range(3)`: it holds numbers."""
    loop = context.parents.of(file, target)
    if not isinstance(loop, ast.For) or loop.target is not target:
        return False
    function = getattr(loop.iter, "func", None)
    if not isinstance(loop.iter, ast.Call) or not isinstance(function, ast.Name):
        return False
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(
        function
    )
    return (
        len(occurrences) == 1
        and not occurrences[0].alternatives
        and occurrences[0].symbol.kind is SymbolKind.BUILTIN
        and occurrences[0].symbol.name == "range"
        and why_name_may_not_be_the_builtin(context, occurrences[0]) is None
    )


def _is_in_a_loop(context: AnalyzedWorkspace, file: SourceFile, node: ast.AST) -> bool:
    parent = context.parents.of(file, node)
    while parent is not None and not isinstance(parent, _FUNCTIONS):
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.While)):
            return True
        parent = context.parents.of(file, parent)
    return False


def _check_target_is_unread(
    context: AnalyzedWorkspace, file: SourceFile, target: ast.expr
) -> None:
    def used(why: str, location: Location) -> RefusalError:
        return RefusalError(_Codes.RETURNED_VALUE_IS_USED, why, location)

    location = file.location_of_node(target)
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(target)
    if not (
        isinstance(target, ast.Name)
        and len(occurrences) == 1
        and occurrences[0].symbol.kind is SymbolKind.BINDING
        and occurrences[0].symbol.scope
        and occurrences[0].symbol.scope[-1].kind is ScopeKind.FUNCTION
        and occurrences[0].scope.path == occurrences[0].symbol.scope
    ):
        raise used(
            "The value goes to something other than a variable of the function that makes the call, such as a global, "
            "which other code may read.",
            location,
        )
    variable = occurrences[0].symbol
    for occurrence in context.bindings.occurrences:
        if (
            occurrence.symbol == variable or variable in occurrence.alternatives
        ) and occurrence.role is not OccurrenceRole.WRITE:
            raise used(
                f"{occurrence.source_name} is read, deleted, or declared here.",
                _location_of(context, occurrence),
            )
    for _, description, where in find_dynamic_access(context, [variable]):
        raise RefusalError(
            _Codes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may use {variable.name} by its spelling.",
            where,
        )


def _location_of(context: AnalyzedWorkspace, occurrence: Occurrence) -> Location:
    return context.file(occurrence.file).location_of_offsets(
        occurrence.start_offset, occurrence.end_offset
    )


# ---- the edits ---------------------------------------------------------------------------------------------


def _edit(workspace: Workspace, shorter: _Shorter, index: int) -> TextEdit:
    file, elements = shorter.file, shorter.elements.elts
    spans = [(file.start_offset(one), file.end_offset(one)) for one in elements]
    if len(elements) == 2:
        left = elements[1 - index]
        start, end = file.start_offset(shorter.whole), file.end_offset(shorter.whole)
        text = file.text[slice(*spans[1 - index])]
        if isinstance(
            left, (newer_syntax.NamedExpr, ast.Yield)
        ) or not is_the_same_without_parentheses(text, left):
            text = f"({text})"
        if start > 0 and ("a" + file.text[start - 1]).isidentifier():
            text = f" {text}"
        if end < len(file.text) and ("a" + file.text[end]).isidentifier():
            text = f"{text} "
        return workspace.edit(file.path, start, end, text)
    if index + 1 < len(spans):
        start, end = spans[index][0], spans[index + 1][0]
        between = file.text[spans[index][1] : end]
    else:
        start, end = spans[index - 1][1], spans[index][1]
        between = file.text[start : spans[index][0]]
    if _A_COMMA.fullmatch(between) is None:
        raise RefusalError(
            _Codes.LAYOUT_NOT_SUPPORTED,
            "Parentheses or a line continuation are next to the value, so it cannot be removed cleanly.",
            file.location_of_node(elements[index]),
        )
    return workspace.edit(file.path, start, end, "")


def _verify_trees(
    workspace: Workspace, new_workspace: Workspace, lists: list[_Shorter], index: int
) -> None:
    for path in {one.file.path for one in lists}:
        tree = workspace.file(path).tree
        expected = copy.deepcopy(tree)
        copies = {id(old): new for old, new in zip(ast.walk(tree), ast.walk(expected))}
        replacements = {}
        for one in lists:
            if one.file.path != path:
                continue
            elements = copies[id(one.elements)]
            del elements.elts[index]  # type: ignore[attr-defined]
            if len(elements.elts) == 1:  # type: ignore[attr-defined]
                replacements[id(copies[id(one.whole)])] = elements.elts[0]  # type: ignore[attr-defined]
        _replace_nodes(expected, replacements)
        if syntax_trees.dump(expected) != syntax_trees.dump(
            new_workspace.file(path).tree
        ):
            raise RefusalError(
                RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                f"{path} changed in a way other than removing the value.",
            )


def _replace_nodes(tree: ast.AST, replacements: dict[int, ast.AST]) -> None:
    class Replacer(ast.NodeTransformer):
        def visit(self, node: ast.AST) -> ast.AST:
            return self.generic_visit(replacements.get(id(node), node))

    Replacer().visit(tree)


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--allow-earlier-release",
        action="store_true",
        help="remove a value although it may be an object that does something when it is freed, which then happens "
        "earlier; this can change behavior",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="remove-unused-returned-value",
    help="stop returning a value that no caller reads",
    location_kind=AtCursor(),
    request_class=RemoveUnusedReturnedValueRequest,
    run=remove_unused_returned_value,
    request_from_options=lambda location, options: RemoveUnusedReturnedValueRequest(
        location.file,
        location.start,
        location.selection_pattern,
        allow_earlier_release=true_or_false_option(
            options, ALLOW_EARLIER_RELEASE_OPTION
        ),
    ),
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: (
        RemoveUnusedReturnedValueRequest(
            location.file,
            location.start,
            location.selection_pattern,
            allow_earlier_release=arguments.allow_earlier_release,
        )
    ),
)
