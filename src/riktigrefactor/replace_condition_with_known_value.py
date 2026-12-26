"""Replace Condition with Known Value: in a branch where an `if` statement already decided a condition, writes `True` or
`False` in place of a repeat of it.

See docs/replace-condition-with-known-value.md.
"""

from __future__ import annotations

import ast
import copy
from collections.abc import Iterator
from typing import Tuple

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.changes_of_flags import attribute_change
from riktigrefactor.conditions_on_locals import (
    VARIABLE_MAY_CHANGE,
    ConditionsOnLocals,
    LocalTest,
    add_options_that_assume_plain_values,
    local_test,
    not_supported,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import (
    ALLOW_UNPROVEN_BOOLEAN_OPTION,
    RefusalCodes,
    RefusalError,
    ReplaceConditionWithKnownValueRequest,
    Result,
    Success,
    allow_custom_equality_from_options,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import OverRange, RefactoringDescriptor
from riktigrefactor.selected_expression import SelectedExpression, selected_expression
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ReplaceConditionWithKnownValueCodes:
    """The refusal codes of Replace Condition with Known Value (see refusal-codes.md)."""

    CONDITION_NOT_KNOWN = "condition-not-known"
    CONDITION_VALUE_IS_USED = "condition-value-is-used"
    DROPPED_CODE_NOT_SUPPORTED = "dropped-operand-not-supported"


_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_NODES_THAT_CAN_BE_DROPPED = (
    ast.Constant,
    ast.Name,
    ast.Attribute,
    ast.Subscript,
    ast.Slice,
    ast.Call,
    ast.keyword,
    ast.Starred,
    ast.Tuple,
    ast.List,
    ast.Compare,
    ast.BoolOp,
    ast.BinOp,
    ast.UnaryOp,
    ast.expr_context,
    ast.operator,
    ast.unaryop,
    ast.boolop,
    ast.cmpop,
)
"""Expressions that change nothing about the function by being there: no scope, assignment, `yield`, or `await`."""

Span = Tuple[int, int]


@experimental_refactoring
def replace_condition_with_known_value(
    request: ReplaceConditionWithKnownValueRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    selection = selected_expression(request.file, request.start, request.end, workspace)
    file, repeat = selection.file, selection.expression
    _check_place(selection)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    conditions = ConditionsOnLocals(
        context, file, request.allow_custom_equality, request.allow_unproven_boolean
    )
    known_values = _KnownValues(context, selection, conditions)
    value = known_values.value_of(repeat)
    if value is None:
        raise RefusalError(
            ReplaceConditionWithKnownValueCodes.CONDITION_NOT_KNOWN,
            "No if statement around the selection decides this condition: the selection is in no branch where the "
            "same variable was compared with the same value, or where a comparison with another value was true.",
            file.location_of_node(repeat),
        )
    known_values.check_unknown_tests_cannot_raise()
    if not _gives_a_bool(repeat) and not _only_truth_matters(selection, repeat):
        raise RefusalError(
            ReplaceConditionWithKnownValueCodes.CONDITION_VALUE_IS_USED,
            f"Only the truth of the condition is known, and its value is used here: it may be something other than "
            f"{value}.",
            file.location_of_node(repeat),
        )
    text = _separated(file.text, selection.start, selection.end, str(value))
    edits = (workspace.edit(file.path, selection.start, selection.end, text),)
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _check_tree(file.tree, new_workspace.file(file.path).tree, repeat, value)
    return Success(workspace.root_text, edits, tuple(conditions.warnings))


def _check_place(selection: SelectedExpression) -> None:
    if not isinstance(getattr(selection.expression, "ctx", ast.Load()), ast.Load):
        raise not_supported(selection.file.location_of_node(selection.expression))
    node: ast.AST | None = selection.expression
    while node is not None and not isinstance(node, ast.stmt):
        if isinstance(node, (ast.JoinedStr, newer_syntax.pattern)) or type(
            node
        ).__name__ in ("TemplateStr", "Interpolation"):
            raise not_supported(selection.file.location_of_node(selection.expression))
        node = selection.parents.get(id(node))


class _KnownValues:
    def __init__(
        self,
        context: AnalyzedWorkspace,
        selection: SelectedExpression,
        conditions: ConditionsOnLocals,
    ) -> None:
        self.context = context
        self.selection = selection
        self.file = selection.file
        self.conditions = conditions
        self.branches = list(_branches_around(selection))
        self.unknown_tests: list[LocalTest] = []

    def value_of(self, condition: ast.expr) -> bool | None:
        """The truth of the condition; None when it is not known, and evaluating it has no effect."""
        if isinstance(condition, ast.Constant) and isinstance(condition.value, bool):
            return condition.value
        if isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
            value = self.value_of(condition.operand)
            return None if value is None else not value
        if isinstance(condition, ast.BoolOp):
            return self._value_of_operands(condition)
        test = local_test(condition)
        if test is None:
            raise not_supported(self.file.location_of_node(condition))
        symbol = self.conditions.check_has_no_effect(test)
        value = self._implied_value(test, symbol)
        if value is None:
            self.unknown_tests.append(test)
        return value

    def check_unknown_tests_cannot_raise(self) -> None:
        """The program no longer evaluates them, and an unbound variable would have raised there."""
        for test in self.unknown_tests:
            self.conditions.check_is_bound(test)

    def _value_of_operands(self, condition: ast.BoolOp) -> bool | None:
        decisive = isinstance(condition.op, ast.Or)
        all_are_known = True
        for index, operand in enumerate(condition.values):
            value = self.value_of(operand)
            if value is decisive:
                for dropped in condition.values[index + 1 :]:
                    self._check_can_be_dropped(dropped)
                return decisive
            all_are_known = all_are_known and value is not None
        return (not decisive) if all_are_known else None

    def _check_can_be_dropped(self, operand: ast.expr) -> None:
        """The operand never runs, but its presence could still decide how the function compiles."""
        module = self.context.bindings.module_of_file(self.file.path)
        for node in ast.walk(operand):
            can_be_dropped = isinstance(node, _NODES_THAT_CAN_BE_DROPPED)
            if isinstance(node, ast.Name):
                can_be_dropped = node.id != "super" and all(
                    not occurrence.alternatives
                    and (
                        occurrence.symbol.kind is SymbolKind.BUILTIN
                        or occurrence.symbol.is_module_global
                        or occurrence.scope.path == occurrence.symbol.scope
                    )
                    and occurrence.scope.kind is ScopeKind.FUNCTION
                    for occurrence in module.occurrences_of_node(node)
                )
            if not can_be_dropped:
                raise RefusalError(
                    ReplaceConditionWithKnownValueCodes.DROPPED_CODE_NOT_SUPPORTED,
                    "This operand never runs, but dropping it might change how the function compiles, or which "
                    "variables its functions share. Select only the operand before it.",
                    self.file.location_of_node(node)
                    if hasattr(node, "lineno")
                    else self.file.location_of_node(operand),
                )

    def _implied_value(self, test: LocalTest, symbol: Symbol) -> bool | None:
        change = None
        for branch, condition_is_true in self.branches:
            for earlier, earlier_is_true in _facts(branch.test, condition_is_true):
                if earlier.name.id != test.name.id:
                    continue
                value = test.truth_implied_by(earlier, earlier_is_true)
                if value is None:
                    continue
                change = self._change_after(branch, symbol, test.attribute)
                if change is None:
                    return value
        if change is not None:
            changing_file, start, end = change
            raise RefusalError(
                VARIABLE_MAY_CHANGE,
                f"{test.text} is bound or deleted here, which may run after the if statement tested it and before "
                "the selection does.",
                changing_file.location_of_offsets(start, end),
            )
        return None

    def _change_after(
        self, branch: ast.If, symbol: Symbol, attribute: str | None
    ) -> tuple[SourceFile, int, int] | None:
        spans = list(_code_that_may_run_between(self.selection, branch))
        for occurrence in self.conditions.occurrences_of(symbol):
            if occurrence.role is not OccurrenceRole.READ and any(
                start <= occurrence.start_offset < end for start, end in spans
            ):
                return self.file, occurrence.start_offset, occurrence.end_offset
        if attribute is None:
            return None
        return attribute_change(
            self.context,
            self.file,
            self.selection.expression,
            spans,
            symbol.name,
            attribute,
        )


def _branches_around(selection: SelectedExpression) -> Iterator[tuple[ast.If, bool]]:
    """The `if` statements of the same function that have the selection in a branch, from the inside out, and what
    their condition was there. An `elif` is an `if` in the `else` branch of the clause before it.
    """
    child: ast.AST = selection.expression
    parent = selection.parents.get(id(child))
    while parent is not None and not isinstance(
        parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    ):
        if isinstance(parent, ast.If) and child is not parent.test:
            yield parent, any(child is statement for statement in parent.body)
        child, parent = parent, selection.parents.get(id(parent))


def _facts(condition: ast.expr, is_true: bool) -> Iterator[tuple[LocalTest, bool]]:
    """What is certain about each test when the whole condition is true, or false."""
    if isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
        yield from _facts(condition.operand, not is_true)
    elif isinstance(condition, ast.BoolOp):
        if isinstance(condition.op, ast.And) == is_true:
            for value in condition.values:
                yield from _facts(value, is_true)
    else:
        test = local_test(condition)
        if test is not None:
            yield test, is_true


def _code_that_may_run_between(
    selection: SelectedExpression, branch: ast.If
) -> Iterator[Span]:
    """The code that may run after the branch's condition was tested and before the selection is evaluated.

    A loop around the selection, inside the branch, may have run any of its code before. Of an `if` around the
    selection, the branches that the selection is not in did not run. Of any other statement, everything that is
    written before may have; inside one statement, the order of evaluation is not the order of the text, so all of it
    counts.
    """
    file = selection.file

    def span(node: ast.AST) -> Span:
        return file.start_offset(node), file.end_offset(node)

    yield span(branch.test)
    child: ast.AST = selection.expression
    parent = selection.parents[id(child)]
    while not isinstance(child, ast.stmt):
        child, parent = parent, selection.parents[id(parent)]
    if isinstance(child, ast.If):
        yield span(child.test)
    else:
        yield span(child)
    while True:
        if isinstance(parent, ast.If):
            block = parent.body
            if not any(child is statement for statement in block):
                block = parent.orelse
            for statement in block:
                if statement is child:
                    break
                yield span(statement)
            if parent is branch:
                return
            yield span(parent.test)
        elif isinstance(parent, _LOOPS):
            yield span(parent)
        else:
            yield _start(file, parent), _start(file, child)
        child, parent = parent, selection.parents[id(parent)]


def _start(file: SourceFile, node: ast.AST) -> int:
    if isinstance(node, newer_syntax.match_case):
        node = node.pattern
    return file.start_offset(node)


def _gives_a_bool(condition: ast.expr) -> bool:
    """Whether the condition's value is `True` or `False`, given that its comparisons are the builtin ones."""
    if isinstance(condition, ast.BoolOp):
        return all(_gives_a_bool(value) for value in condition.values)
    return not isinstance(condition, (ast.Name, ast.Attribute))


def _only_truth_matters(selection: SelectedExpression, node: ast.AST) -> bool:
    parent: ast.AST | None = selection.parents.get(id(node))
    if isinstance(parent, (ast.If, ast.While, ast.IfExp, ast.Assert)):
        return parent.test is node
    if isinstance(parent, ast.BoolOp):
        return _only_truth_matters(selection, parent)
    return isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not)


def _separated(text: str, start: int, end: int, value: str) -> str:
    """The value, with spaces where it would otherwise join the word before or after it, as in `not(a)`."""
    if start > 0 and ("a" + text[start - 1]).isidentifier():
        value = " " + value
    if end < len(text) and ("a" + text[end]).isidentifier():
        value += " "
    return value


def _check_tree(
    old: ast.Module, new: ast.Module, repeat: ast.expr, value: bool
) -> None:
    """The new tree is the old one with only the selection replaced."""

    class Replacer(ast.NodeTransformer):
        def visit(self, node: ast.AST) -> ast.AST:
            if node is counterpart:
                return ast.Constant(value)
            return super().visit(node)

    index = next(i for i, node in enumerate(ast.walk(old)) if node is repeat)
    expected = copy.deepcopy(old)
    counterpart = list(ast.walk(expected))[index]
    if syntax_trees.dump(Replacer().visit(expected)) != syntax_trees.dump(new):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED,
            "The new code is not the original with only the condition replaced.",
        )


DESCRIPTOR = RefactoringDescriptor(
    name="replace-condition-with-known-value",
    help="write True or False for a condition that an if statement around it already decided",
    location_kind=OverRange("the condition"),
    request_class=ReplaceConditionWithKnownValueRequest,
    run=replace_condition_with_known_value,
    request_from_options=lambda location, options: (
        ReplaceConditionWithKnownValueRequest(
            location.file,
            location.start,
            location.end,
            allow_custom_equality_from_options(options),
            location.selection_pattern,
            allow_unproven_boolean=true_or_false_option(
                options, ALLOW_UNPROVEN_BOOLEAN_OPTION
            ),
        )
    ),
    add_command_line_options=add_options_that_assume_plain_values,
    request_from_command_line=lambda location, arguments: (
        ReplaceConditionWithKnownValueRequest(
            location.file,
            location.start,
            location.end,
            arguments.allow_custom_equality,
            location.selection_pattern,
            allow_unproven_boolean=arguments.allow_unproven_boolean,
        )
    ),
)
