"""Extract Variable: assigns a selected expression to a new local just before its statement, and uses the local instead.

See docs/extract-variable.md. The expression's evaluation moves to the new statement, ahead of everything its own
statement evaluates before it, so the tool refuses unless that cannot be observed.
"""

from __future__ import annotations

import argparse
import ast
import shlex
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

from riktigrefactor import newer_syntax
from riktigrefactor.all_occurrences import (
    advice_to_give_some,
    in_order_of_the_file,
    occurrences_in_scope,
    range_text,
    reasons_against,
    reasons_against_what_is_no_value,
)
from riktigrefactor.attribute_reads import (
    dictionary_that_is_kept,
    variable_of_attribute_reads,
    visible_changes_of_attributes,
)
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.extract_iife import extract_iife
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.local_variables import (
    DYNAMIC_ACCESS_POSSIBLE,
    is_in_generator_expression,
)
from riktigrefactor.names_in_strings import global_may_be_rebound
from riktigrefactor.names_set_from_outside import why_name_may_not_be_the_builtin
from riktigrefactor.new_local_name import (
    NewLocalNameCodes,
    check_name_is_unused_in_function,
    check_new_local_name,
)
from riktigrefactor.possible_changes import changes_between
from riktigrefactor.protocol import (
    ADDITIONAL_OCCURRENCES_OPTION,
    ALL_OCCURRENCES_OPTION,
    ALLOW_ATTRIBUTE_READS_OPTION,
    ALLOW_REPEATED_TRUTH_TESTS_OPTION,
    ExtractIifeRequest,
    ExtractVariableRequest,
    Location,
    Reason,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    RefusalForSeveralReasons,
    Result,
    Success,
    TextEdit,
    allow_fewer_evaluations_from_options,
    experimental_refactoring,
    locations_from_json,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    add_option_for_repeated_truth_tests,
    add_options_for_additional_occurrences,
    additional_occurrences_from_command_line,
    required_name,
)
from riktigrefactor.repeated_truth_tests import (
    SUGGESTION_TO_ALLOW_REPEATED_TRUTH_TESTS,
    operand_whose_test_may_be_seen,
    truth_tested_again,
)
from riktigrefactor.selected_expression import SelectedExpression, selected_expression
from riktigrefactor.selection_pattern import (
    check_location_pattern,
    check_selection_pattern,
    with_further_locations_found,
)
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Scope,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    newline_of,
)
from riktigrefactor.syntax_trees import is_same_code
from riktigrefactor.truth_tests import (
    is_compiled_to_jumps_when_tested,
    may_be_tested_by_jumps,
)
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace


class ExtractVariableCodes:
    """The refusal codes of Extract Variable (see refusal-codes.md)."""

    INVALID_IDENTIFIER = NewLocalNameCodes.INVALID_IDENTIFIER
    NAME_ALREADY_USED = NewLocalNameCodes.NAME_ALREADY_USED
    STATEMENT_NOT_SUPPORTED = "statement-not-supported"
    EXPRESSION_NOT_EXTRACTABLE = "expression-not-extractable"
    EVALUATED_CONDITIONALLY = "evaluated-conditionally"
    EVALUATION_ORDER_CHANGES = "evaluation-order-changes"
    OCCURRENCE_NOT_EQUAL = "occurrence-not-equal"
    OCCURRENCE_NOT_SUPPORTED = "occurrence-not-supported"
    EXPRESSION_NOT_STABLE = "expression-not-stable"
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"


FEWER_EVALUATIONS_WARNING = "fewer-evaluations"
ATTRIBUTE_READS_ASSUMED_WARNING = "attribute-reads-assumed"

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_NESTED_SCOPE_NODES = (
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)
_SOURCE_TEXT_STRING_NODES = tuple(
    getattr(ast, name)
    for name in ("JoinedStr", "TemplateStr", "FormattedValue", "Interpolation")
    if hasattr(ast, name)
)
_TYPE_ALIAS_NODES = (ast.TypeAlias,) if hasattr(ast, "TypeAlias") else ()
_ROLES_THAT_CHANGE_NO_VALUE = frozenset(
    {
        OccurrenceRole.READ,
        OccurrenceRole.PARAMETER,
        OccurrenceRole.ANNOTATION_ONLY,
        OccurrenceRole.GLOBAL_DECLARATION,
        OccurrenceRole.NONLOCAL_DECLARATION,
    }
)
_GLOBAL_BINDING_ROLES_THAT_RUN_ONCE = frozenset(
    {OccurrenceRole.WRITE, OccurrenceRole.DEFINITION, OccurrenceRole.IMPORT_BINDING}
)


def _refuse(
    code: str, message: str, file: SourceFile | None = None, node: ast.AST | None = None
) -> RefusalError:
    location = (
        file.location_of_node(node) if file is not None and node is not None else None
    )
    return RefusalError(code, message, location)


@experimental_refactoring
def extract_variable(request: ExtractVariableRequest, workspace: Workspace) -> Result:
    if request.all_occurrences:
        return _extract_with_every_occurrence(request, workspace)
    return _extract(request, workspace)


def _extract(
    request: ExtractVariableRequest,
    workspace: Workspace,
    refuses_changes_of_objects: bool = False,
) -> Success:
    request = with_further_locations_found(request, workspace)
    check_selection_pattern(request, workspace)
    for location in request.additional_occurrences:
        check_location_pattern(location, workspace)
    check_new_local_name(request.new_name)
    selection = selected_expression(request.file, request.start, request.end, workspace)
    file, parents, expression = selection.file, selection.parents, selection.expression
    _check_expression_can_stand_alone(file, expression)
    seen_operand = _operand_whose_second_test_may_be_seen(workspace, file, expression)
    refused_operand = None if request.allow_repeated_truth_tests else seen_operand
    _check_truth_is_tested_as_often(file, parents, expression, refused_operand)
    evaluated_before, statement = _evaluated_before_in_statement(
        file, parents, expression
    )
    function = function_of_statement(file, parents, statement)
    _check_statement_starts_its_line(file, statement)

    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    bindings = context.bindings
    function_scope = bindings.module_of_file(file.path).scope_of(function)
    if function_scope is None:
        raise RefusalError(
            RefusalCodes.UNSUPPORTED_SCOPING,
            "The function's scope is not in the binding model.",
        )
    new_symbol = Symbol(
        SymbolKind.BINDING, file.module_key, function_scope.path, request.new_name
    )
    check_name_is_unused_in_function(file, function, request.new_name)
    for _, description, location in find_dynamic_access(context, [new_symbol]):
        raise RefusalError(
            DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may see the new variable by its spelling.",
            location,
        )

    stability = _Stability(context, file, parents, function_scope, statement)
    for earlier in evaluated_before:
        for node in ast.walk(earlier):
            if isinstance(node, newer_syntax.NamedExpr):
                raise _refuse(
                    ExtractVariableCodes.EVALUATION_ORDER_CHANGES,
                    "This assignment with := is evaluated before the selection in its statement, and the selection "
                    "could read what it assigns.",
                    file,
                    node,
                )
    if evaluated_before and not stability.is_stable(expression):
        for earlier in evaluated_before:
            if not stability.is_stable(earlier):
                raise _refuse(
                    ExtractVariableCodes.EVALUATION_ORDER_CHANGES,
                    "This is evaluated before the selection in its statement, and the order might be observed: "
                    "it or the selection may run code, raise, or read something the other could change. "
                    "Select a larger expression that includes it, or one that is evaluated first.",
                    file,
                    earlier,
                )

    additional = _additional_occurrences(
        workspace,
        selection,
        statement,
        request.additional_occurrences,
        refused_operand,
    )
    warnings: tuple[RefactoringWarning, ...] = ()
    if seen_operand is not None and any(
        may_be_tested_by_jumps(place.expression, lambda node: parents.get(id(node)))
        for place in (selection, *additional)
    ):
        warnings = (truth_tested_again(file, seen_operand),)
    if additional and not _one_value_can_serve_every_occurrence(
        stability, selection, additional
    ):
        _check_fewer_evaluations_are_allowed(
            stability,
            selection,
            additional,
            request,
            refuses_changes_of_objects,
        )
        warnings = (*warnings, _warning_about_one_evaluation(selection, request))

    edits, layout = _edits(
        workspace, selection, statement, additional, request.new_name
    )
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    _check_new_bindings(
        bindings,
        analyze_workspace(new_workspace),
        selection,
        additional,
        layout,
        new_symbol,
    )
    return Success(workspace.root_text, tuple(edits), warnings)


# --------------------------------------------------------------------------------------------------------------------
# Every occurrence
# --------------------------------------------------------------------------------------------------------------------


def _extract_with_every_occurrence(
    request: ExtractVariableRequest, workspace: Workspace
) -> Success:
    """As if the first occurrence were selected and all others given, or a refusal with a reason for each obstacle."""
    check_selection_pattern(request, workspace)
    check_new_local_name(request.new_name)
    found = _EveryOccurrence(request, workspace)
    if not found.reasons_against_what_is_no_value:
        first, *others = found.occurrences
        try:
            result = found.extract(first, others)
        except RefusalError:
            pass  # what follows finds every reason, and tries the other occurrences in the statement as the first
        else:
            return replace(result, replaced_occurrences=1 + len(others))
    found.find_first()
    reasons = found.obstacles()
    if not reasons:
        try:
            result = found.extract(found.first, found.others)
        except RefusalError as refusal:
            reasons = [refusal.to_reason()]
        else:
            return replace(result, replaced_occurrences=1 + len(found.others))
    advice = found.advice()
    if advice:
        first_reason = reasons[0]
        suggestion = " ".join(filter(None, (first_reason.suggestion, *advice)))
        reasons = [replace(first_reason, suggestion=suggestion), *reasons[1:]]
    raise RefusalForSeveralReasons(reasons)


class _EveryOccurrence:
    def __init__(self, request: ExtractVariableRequest, workspace: Workspace) -> None:
        self.request = request
        self.workspace = workspace
        self.selection = selected_expression(
            request.file, request.start, request.end, workspace
        )
        file, parents = self.selection.file, self.selection.parents
        _check_expression_can_stand_alone(file, self.selection.expression)
        self.function = function_of_statement(
            file, parents, statement_of(parents, self.selection.expression)
        )
        self.context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
        self.module = self.context.bindings.module_of_file(file.path)
        in_scope = occurrences_in_scope(
            file, self.module, self.function.body, self.selection.expression
        )
        self.reasons_against_what_is_no_value = reasons_against_what_is_no_value(
            file, ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED, in_scope
        )
        self.occurrences = [self._selection_of(node) for node in in_scope.values]
        if self.selection not in self.occurrences:
            raise _refuse(
                ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
                "The selection is not an expression of the function, but part of the text of a string.",
                file,
                self.selection.expression,
            )
        self.why_first_is_refused: Reason | None = None
        self.first, *self.others = self.occurrences

    def _selection_of(self, node: ast.expr) -> SelectedExpression:
        if node is self.selection.expression:
            return self.selection
        file = self.selection.file
        return SelectedExpression(
            file,
            self.selection.parents,
            file.start_offset(node),
            file.end_offset(node),
            node,
        )

    def find_first(self) -> None:
        """Of the occurrences in the first statement that has one, the first that Extract Variable accepts alone."""
        parents = self.selection.parents
        statement = statement_of(parents, self.occurrences[0].expression)
        for occurrence in self.occurrences:
            if statement_of(parents, occurrence.expression) is not statement:
                continue
            try:
                self.extract(occurrence, [])
            except RefusalError as refusal:
                self.why_first_is_refused = (
                    self.why_first_is_refused or refusal.to_reason()
                )
            else:
                self.why_first_is_refused = None
                self.first = occurrence
                self.others = [one for one in self.occurrences if one is not occurrence]
                return

    def location_of(self, occurrence: SelectedExpression) -> Location:
        return occurrence.file.location_of_offsets(occurrence.start, occurrence.end)

    def extract(
        self,
        selected: SelectedExpression,
        others: list[SelectedExpression],
        **options: bool,
    ) -> Success:
        location = self.location_of(selected)
        return _extract(
            replace(
                self.request,
                start=location.start,
                end=location.end,
                selection_pattern=None,
                all_occurrences=False,
                additional_occurrences=tuple(map(self.location_of, others)),
                **options,
            ),
            self.workspace,
            refuses_changes_of_objects=True,
        )

    def obstacles(self) -> list[Reason]:
        """In the order of the file."""
        reasons = list(self.reasons_against_what_is_no_value)
        if self.why_first_is_refused is not None:
            reasons.append(self.why_first_is_refused)
        reasons.extend(self._reasons_against(self.first, self.others).values())
        if self.others:
            reasons.extend(self._reasons_against_one_evaluation())
        return in_order_of_the_file(reasons)

    def _reasons_against_one_evaluation(self) -> list[Reason]:
        first, others = self.first, self.others
        stability = self._stability_at(first)
        if _one_value_can_serve_every_occurrence(stability, first, others):
            return []
        trusts_attributes = _trusts_attribute_reads(first, self.request)
        if trusts_attributes:
            refusal = _why_the_value_may_change_unseen(stability, first)
            if refusal is not None:
                return [refusal.to_reason()]
        changes = _changes_in_the_middle(
            stability, first, others, True, trusts_attributes
        )
        reasons = [
            Reason(
                ExtractVariableCodes.EXPRESSION_NOT_STABLE,
                _WHY_A_CHANGE_IS_REFUSED,
                change,
            )
            for change in changes
        ]
        is_only_changed = isinstance(first.expression, ast.Name) and changes
        is_allowed = self.request.allow_fewer_evaluations or trusts_attributes
        if not is_only_changed and not is_allowed:
            reasons.append(_why_one_value_is_not_enough(first).to_reason())
        return reasons

    def _stability_at(self, first: SelectedExpression) -> _Stability:
        return _Stability(
            self.context,
            first.file,
            first.parents,
            self.module.existing_scope_of(self.function),
            statement_of(first.parents, first.expression),
        )

    def _reasons_against(
        self, first: SelectedExpression, others: list[SelectedExpression]
    ) -> dict[int, Reason]:
        statement = statement_of(first.parents, first.expression)
        refused_operand = None
        if not self.request.allow_repeated_truth_tests:
            refused_operand = _operand_whose_second_test_may_be_seen(
                self.workspace, first.file, first.expression
            )
        return reasons_against(
            lambda node: _check_additional_occurrence(
                first,
                statement,
                self.function,
                self._selection_of(node),
                refused_operand,
            ),
            [one.expression for one in others],
        )

    def advice(self) -> list[str]:
        """What succeeds instead; each was tried."""
        advice = []
        if self._succeeds_with_attribute_reads_allowed():
            advice.append(_suggestion_to_allow_attribute_reads(self.first))
        for first in (self.first, self.selection):
            also = self._others_that_can_be_given(first)
            if also:
                at_start = None if first is self.selection else self.location_of(first)
                advice.append(advice_to_give_some(also, at_start))
                break
        command = self._command_that_calls_one_function()
        if command:
            advice.append(
                "To have one place to change the expression, make it a function that each occurrence calls with the "
                f"values of that moment: `{command}`"
            )
        return advice

    def _succeeds_with_attribute_reads_allowed(self) -> bool:
        if (
            self.request.allow_attribute_reads
            or variable_of_attribute_reads(self.first.expression) is None
        ):
            return False
        try:
            self.extract(self.first, self.others, allow_attribute_reads=True)
        except RefusalError:
            return False
        return True

    def _others_that_can_be_given(self, first: SelectedExpression) -> list[Location]:
        """None when the selection cannot be among them."""
        if not (
            self.request.allow_fewer_evaluations
            or _trusts_attribute_reads(first, self.request)
            or _one_value_can_serve_every_occurrence(
                self._stability_at(first), first, []
            )
        ):
            return []
        others = [one for one in self.occurrences if one is not first]
        refused = self._reasons_against(first, others)
        safe = [one for one in others if id(one.expression) not in refused]
        while safe and (first is self.selection or self.selection in safe):
            try:
                self.extract(first, safe)
            except RefusalError:
                safe.pop()  # what changes the value may come after the ones before it
            else:
                return [self.location_of(one) for one in safe]
        return []

    def _command_that_calls_one_function(self) -> str | None:
        """Extract IIFE of every occurrence, where that gives one place to change an expression that has something to change."""
        if (
            isinstance(self.selection.expression, (ast.Name, ast.Constant, ast.Lambda))
            or not 2 <= len(self.occurrences) <= _MOST_OCCURRENCES_TO_TRY
        ):
            return None
        where = self.location_of(self.selection)
        name = self.request.new_name
        request = ExtractIifeRequest(
            where.file, where.start, where.end, new_name=name, all_occurrences=True
        )
        if not isinstance(extract_iife(request, self.workspace), Success):
            return None
        root, file = self.workspace.root_text, where.file
        return (
            f"riktig-py extract-iife --workspace {shlex.quote(root)} --file {shlex.quote(file)} "
            f"--range {range_text(where)} --new-name {name} --all"
        )


_MOST_OCCURRENCES_TO_TRY = 20


# --------------------------------------------------------------------------------------------------------------------
# The selected expression
# --------------------------------------------------------------------------------------------------------------------


def _check_expression_can_stand_alone(file: SourceFile, expression: ast.expr) -> None:
    """The expression must be a value that can be the right side of an assignment, with no binding of its own.

    Its only scope may be that of a lambda without defaults that is the whole expression: creating that runs no code,
    and the lambda reads the variables it captures when it is called, which stays where it was.
    """
    if isinstance(expression, (ast.Starred, ast.Slice)):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "A starred item or a slice is not a value.",
            file,
            expression,
        )
    if not isinstance(getattr(expression, "ctx", ast.Load()), ast.Load):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "The selection is assigned to or deleted, so it is not a value.",
            file,
            expression,
        )
    for node in ast.walk(expression):
        if isinstance(node, newer_syntax.NamedExpr):
            raise _refuse(
                ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
                "The selection assigns a variable with :=, which could change what is evaluated before it.",
                file,
                node,
            )
        if node is expression and _is_lambda_without_defaults(node):
            continue
        if isinstance(node, _NESTED_SCOPE_NODES):
            raise _refuse(
                ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
                "The selection contains a lambda or a comprehension, which is not supported, unless the whole "
                "selection is one lambda without default arguments.",
                file,
                node,
            )


def _is_lambda_without_defaults(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Lambda)
        and not node.args.defaults
        and all(default is None for default in node.args.kw_defaults)
    )


def _operand_whose_second_test_may_be_seen(
    workspace: Workspace, file: SourceFile, value: ast.expr
) -> ast.expr | None:
    if not is_compiled_to_jumps_when_tested(value):
        return None
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    return operand_whose_test_may_be_seen(context, file, value)


def _check_truth_is_tested_as_often(
    file: SourceFile,
    parents: dict[int, ast.AST],
    place: ast.expr,
    operand: ast.expr | None,
) -> None:
    """`if a and b:` tests `a` once; `v = a and b` tests it, and `if v:` tests the `a` it kept again.

    `operand` is the one for which that could be seen, or None.
    """
    if operand is None or not may_be_tested_by_jumps(
        place, lambda node: parents.get(id(node))
    ):
        return
    raise RefusalError(
        ExtractVariableCodes.TRUTH_TEST_COUNT_CHANGES,
        "Python tests each operand of a condition once, by jumping; assigned to a variable, the operand that decides "
        "it would be tested for truth twice. That could be seen for "
        f"`{file.text_of(operand)}`, which is not proven to be a bool or another plain value.",
        file.location_of_node(place),
        SUGGESTION_TO_ALLOW_REPEATED_TRUTH_TESTS,
    )


def _evaluated_before_in_statement(
    file: SourceFile, parents: dict[int, ast.AST], expression: ast.expr
) -> tuple[list[ast.AST], ast.stmt]:
    """What the statement evaluates before the expression, and the statement; refuses if it is not evaluated exactly once.

    Follows the Language Reference's evaluation order (left to right, the value of an assignment before its targets)
    from the expression up to its statement, and refuses every construct it does not model.
    """
    evaluated_before: list[ast.AST] = []
    child: ast.AST = expression
    while True:
        parent = parents.get(id(child))
        if parent is None:
            raise _refuse(
                ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
                "The selection is not in a statement.",
            )
        if isinstance(parent, ast.stmt):
            evaluated_before[:0] = _evaluated_before_in_statement_itself(
                file, parent, child
            )
            return evaluated_before, parent
        evaluated_before[:0] = _evaluated_before_in_expression(file, parent, child)
        child = parent


def _evaluated_before_in_expression(
    file: SourceFile, parent: ast.AST, child: ast.AST
) -> list[ast.AST]:
    def conditional(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.EVALUATED_CONDITIONALLY,
            f"The selection {why}, so it is not always evaluated exactly once; a variable assigned before the "
            "statement would evaluate it every time.",
            file,
            parent if hasattr(parent, "lineno") else child,
        )

    if isinstance(parent, ast.BoolOp):
        if child is not parent.values[0]:
            raise conditional("is an operand of `and` or `or` after the first")
        return []
    if isinstance(parent, ast.IfExp):
        if child is not parent.test:
            raise conditional("is a branch of a conditional expression")
        return []
    if isinstance(parent, ast.Compare):
        if child is parent.left:
            return []
        if child is parent.comparators[0]:
            return [parent.left]
        raise conditional("is a later operand of a chained comparison")
    if isinstance(parent, ast.BinOp):
        return _before(child, [parent.left, parent.right])
    if isinstance(
        parent,
        (
            ast.UnaryOp,
            ast.Await,
            ast.Yield,
            ast.YieldFrom,
            ast.Starred,
            ast.keyword,
            ast.withitem,  # the `with` statement itself is refused
        ),
    ):
        return []
    if isinstance(parent, ast.Attribute):
        return []
    if isinstance(parent, ast.Subscript):
        return _before(child, [parent.value, parent.slice])
    if isinstance(parent, ast.Slice):
        return _before(child, [parent.lower, parent.upper, parent.step])
    if isinstance(parent, (ast.Tuple, ast.List, ast.Set)):
        return _before(child, parent.elts)
    if isinstance(parent, ast.Dict):
        in_order: list[ast.AST | None] = []
        for key, value in zip(parent.keys, parent.values):
            in_order.extend((key, value))
        return _before(child, in_order)
    if isinstance(parent, ast.Call):
        last_positional = max(
            (file.start_offset(argument) for argument in parent.args), default=-1
        )
        if any(
            file.start_offset(keyword_argument) < last_positional
            for keyword_argument in parent.keywords
        ):
            raise _refuse(
                ExtractVariableCodes.EVALUATION_ORDER_CHANGES,
                "A keyword argument comes before a positional argument in this call, and Python evaluates them in a "
                "different order than they are written; this is not supported.",
                file,
                parent,
            )
        return _before(child, [parent.func, *parent.args, *parent.keywords])
    if isinstance(parent, _SOURCE_TEXT_STRING_NODES):
        raise _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
            "The selection is inside an f-string or template string, which can show its source text.",
            file,
            parent,
        )
    if isinstance(parent, (ast.comprehension, ast.arguments, *_NESTED_SCOPE_NODES)):
        raise conditional("is inside a lambda or a comprehension")
    raise _refuse(
        ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE,
        f"The selection is inside {type(parent).__name__}, where the tool does not model when it is evaluated.",
        file,
        parent if hasattr(parent, "lineno") else child,
    )


def _before(child: ast.AST, in_order: Sequence[ast.AST | None]) -> list[ast.AST]:
    position = next(index for index, node in enumerate(in_order) if node is child)
    return [node for node in in_order[:position] if node is not None]


def _evaluated_before_in_statement_itself(
    file: SourceFile, statement: ast.stmt, child: ast.AST
) -> list[ast.AST]:
    def not_supported(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
            f"The selection {why}. Supported: the value of an expression statement, an assignment, an augmented "
            "assignment, `return`, or `raise`, the condition of an `if` (not `elif`), and the iterable of a `for`.",
            file,
            statement,
        )

    if (
        isinstance(statement, (ast.Expr, ast.Return, ast.Assign))
        and child is statement.value
    ):
        if (
            isinstance(statement, ast.Expr)
            and isinstance(child, ast.Constant)
            and isinstance(child.value, str)
        ):
            raise not_supported("is a string statement, which may be a docstring")
        return []
    if isinstance(statement, ast.AugAssign) and child is statement.value:
        return [statement.target]
    if isinstance(statement, ast.If) and child is statement.test:
        if file.text.startswith("elif", file.start_offset(statement)):
            raise not_supported(
                "is the condition of an `elif`, before which no statement can go"
            )
        return []
    if isinstance(statement, (ast.For, ast.AsyncFor)) and child is statement.iter:
        return []
    if isinstance(statement, ast.Raise):
        return _before(child, [statement.exc, statement.cause])
    if isinstance(statement, (ast.Assign, ast.AugAssign)):
        raise not_supported(
            "is in an assignment target, which is evaluated after the value"
        )
    if isinstance(statement, (ast.While, ast.Assert)):
        raise not_supported(
            "is in a `while` or `assert` condition, which is not evaluated exactly once"
        )
    raise not_supported(
        f"is in a {type(statement).__name__} statement in a position that is not supported"
    )


def function_of_statement(
    file: SourceFile, parents: dict[int, ast.AST], statement: ast.stmt
) -> ast.FunctionDef | ast.AsyncFunctionDef:
    node: ast.AST = statement
    while True:
        node = parents[id(node)]
        if isinstance(node, _FUNCTION_NODES):
            return node
        if isinstance(node, (ast.ClassDef, ast.Module)):
            raise _refuse(
                ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
                "The statement is directly in a class body or at module level, where a new variable is visible as an "
                "attribute; only statements of functions are supported.",
                file,
                statement,
            )


def _check_statement_starts_its_line(file: SourceFile, statement: ast.stmt) -> None:
    start = file.start_offset(statement)
    line_start = file.line_start_offset(file.position_of_offset(start).line)
    if file.text[line_start:start].strip(" \t\f") != "":
        raise _refuse(
            ExtractVariableCodes.STATEMENT_NOT_SUPPORTED,
            "The statement does not start its line (it follows `;` or a colon), so the new assignment has no place.",
            file,
            statement,
        )


# --------------------------------------------------------------------------------------------------------------------
# Additional occurrences
# --------------------------------------------------------------------------------------------------------------------


def _additional_occurrences(
    workspace: Workspace,
    selection: SelectedExpression,
    statement: ast.stmt,
    locations: tuple[Location, ...],
    refused_operand: ast.expr | None,
) -> list[SelectedExpression]:
    file = selection.file
    selection_function = function_of_statement(file, selection.parents, statement)
    found = [selection]
    for location in locations:
        if workspace.file(location.file).path != file.path:
            raise RefusalError(
                ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED,
                "An additional occurrence is in another file.",
                location,
            )
        occurrence = selected_expression(
            location.file, location.start, location.end, workspace
        )
        node = occurrence.expression
        if not is_same_code(node, selection.expression):
            raise _refuse(
                ExtractVariableCodes.OCCURRENCE_NOT_EQUAL,
                "This occurrence is not written the same as the selection.",
                file,
                node,
            )
        if any(occurrence.start == other.start for other in found):
            raise _refuse(
                RefusalCodes.INVALID_SELECTION,
                "The same occurrence is given twice.",
                file,
                node,
            )
        _check_additional_occurrence(
            selection, statement, selection_function, occurrence, refused_operand
        )
        found.append(occurrence)
    return found[1:]


def _check_additional_occurrence(
    selection: SelectedExpression,
    statement: ast.stmt,
    selection_function: ast.AST,
    occurrence: SelectedExpression,
    refused_operand: ast.expr | None,
) -> None:
    file, node = selection.file, occurrence.expression
    block = block_containing(selection.parents, statement)
    _check_truth_is_tested_as_often(file, occurrence.parents, node, refused_operand)
    if not (
        file.start_offset(statement) <= occurrence.start
        and occurrence.end <= file.end_offset(block[-1])
    ):
        raise _refuse(
            ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED,
            "This occurrence is not in the statement of the first one or a later statement of its block, "
            "so the new variable might not be assigned there.",
            file,
            node,
        )
    check_a_local_can_stand_there(occurrence, selection_function)


def block_containing(
    parents: dict[int, ast.AST], statement: ast.stmt
) -> list[ast.stmt]:
    for _, value in ast.iter_fields(parents[id(statement)]):
        if isinstance(value, list) and any(item is statement for item in value):
            return value
    raise RefusalError(
        ExtractVariableCodes.STATEMENT_NOT_SUPPORTED, "The statement is not in a block."
    )


def check_a_local_can_stand_there(
    occurrence: SelectedExpression, selection_function: ast.AST
) -> None:
    def not_supported(why: str) -> RefusalError:
        return _refuse(
            ExtractVariableCodes.OCCURRENCE_NOT_SUPPORTED,
            f"This occurrence is {why}, where the new variable would not behave the same.",
            occurrence.file,
            occurrence.expression,
        )

    child: ast.AST = occurrence.expression
    parent = occurrence.parents.get(id(child))
    while parent is not None and not isinstance(parent, ast.Module):
        if isinstance(parent, _SOURCE_TEXT_STRING_NODES):
            raise not_supported("in an f-string or template string")
        if isinstance(parent, newer_syntax.pattern):
            raise not_supported("in a match pattern")
        if isinstance(parent, ast.AnnAssign) and parent.annotation is child:
            raise not_supported("in an annotation")
        if isinstance(parent, _TYPE_ALIAS_NODES):
            raise not_supported("in a type alias, which is evaluated later")
        if (
            isinstance(parent, ast.Expr)
            and child is occurrence.expression
            and isinstance(child, ast.Constant)
        ):
            raise not_supported("a whole statement")
        if parent is selection_function:
            return
        if isinstance(parent, (*_NESTED_SCOPE_NODES, ast.ClassDef, *_FUNCTION_NODES)):
            raise not_supported("in a nested function, lambda, class, or comprehension")
        child, parent = parent, occurrence.parents.get(id(parent))


def _one_value_can_serve_every_occurrence(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
) -> bool:
    """Whether each occurrence would have got the same value, and the same object, as the one evaluation gives."""
    expression = selection.expression
    if isinstance(expression, ast.Name):
        return stability.is_stable(expression) and not _changes_in_the_middle(
            stability, selection, additional
        )
    if _is_lambda_without_defaults(expression):
        return all(_is_called_at_once(one) for one in (selection, *additional))
    return _is_constant_that_python_makes_once(expression)


def _is_called_at_once(occurrence: SelectedExpression) -> bool:
    """Then nothing gets hold of the lambda, so nothing can tell one from an equal one. It keeps no values: it looks up
    the variables around it when it is called.
    """
    parent = occurrence.parents.get(id(occurrence.expression))
    return isinstance(parent, ast.Call) and parent.func is occurrence.expression


def _check_fewer_evaluations_are_allowed(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
    request: ExtractVariableRequest,
    refuses_changes_of_objects: bool,
) -> None:
    """Even when allowed, a change that the tool sees would leave a later occurrence with an old value."""
    trusts_attributes = _trusts_attribute_reads(selection, request)
    if trusts_attributes:
        refusal = _why_the_value_may_change_unseen(stability, selection)
        if refusal is not None:
            raise refusal
    for change in _changes_in_the_middle(
        stability, selection, additional, refuses_changes_of_objects, trusts_attributes
    ):
        raise RefusalError(
            ExtractVariableCodes.EXPRESSION_NOT_STABLE,
            _WHY_A_CHANGE_IS_REFUSED,
            change,
        )
    if request.allow_fewer_evaluations or trusts_attributes:
        return
    refusal = _why_one_value_is_not_enough(selection)
    if _only_attribute_reads_are_unproven(stability, selection, additional):
        refusal.suggestion = _suggestion_to_allow_attribute_reads(selection)
    raise refusal


def _trusts_attribute_reads(
    selection: SelectedExpression, request: ExtractVariableRequest
) -> bool:
    """The user vouches for attribute reads only, so any other expression is checked as without the option."""
    return (
        request.allow_attribute_reads
        and variable_of_attribute_reads(selection.expression) is not None
    )


def _warning_about_one_evaluation(
    selection: SelectedExpression, request: ExtractVariableRequest
) -> RefactoringWarning:
    location = selection.file.location_of_node(selection.expression)
    if _trusts_attribute_reads(selection, request):
        return RefactoringWarning(
            ATTRIBUTE_READS_ASSUMED_WARNING,
            f"{selection.file.text_of(selection.expression)} is now read once; that gives the same only if reading it "
            "gives the same value at each occurrence and has no side effects.",
            location,
        )
    return RefactoringWarning(
        FEWER_EVALUATIONS_WARNING,
        "The expression is now evaluated once where it was evaluated at each occurrence, so the program "
        "can behave differently.",
        location,
    )


def _suggestion_to_allow_attribute_reads(selection: SelectedExpression) -> str:
    return (
        f"If reading {selection.file.text_of(selection.expression)} gives the same value throughout and has no side "
        f"effects, set the option {ALLOW_ATTRIBUTE_READS_OPTION} (--allow-attribute-reads)."
    )


def _only_attribute_reads_are_unproven(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
) -> bool:
    return (
        variable_of_attribute_reads(selection.expression) is not None
        and _why_the_value_may_change_unseen(stability, selection) is None
        and not _changes_in_the_middle(
            stability, selection, additional, trusts_attributes=True
        )
    )


def _why_the_value_may_change_unseen(
    stability: _Stability, selection: SelectedExpression
) -> RefusalError | None:
    """`item` of `item.name`, when it is no variable of the function: other code can bind it again out of sight. Or
    something holds the object's `__dict__`, and an assignment to one of its items is not seen as one to the attribute.
    """
    name = variable_of_attribute_reads(selection.expression)
    if name is None:
        return None
    module = stability.bindings.module_of_file(selection.file.path)
    assert isinstance(selection.expression, ast.Attribute)
    kept = dictionary_that_is_kept(stability.context, module, selection.expression)
    if kept is not None:
        return _refuse(
            ExtractVariableCodes.EXPRESSION_NOT_STABLE,
            "This may give the dictionary with the object's attributes, through which code can assign them unseen.",
            selection.file,
            kept,
        )
    occurrences = module.occurrences_of_node(name)
    if (
        len(occurrences) == 1
        and not occurrences[0].alternatives
        and occurrences[0].symbol.scope == stability.function_scope.path
    ) or IndependentExpressions(stability.context).is_stable_name(selection.file, name):
        return None
    return _refuse(
        ExtractVariableCodes.EXPRESSION_NOT_STABLE,
        f"{name.id} is not a variable of this function, and other code may bind it again between the occurrences.",
        selection.file,
        name,
    )


def _why_one_value_is_not_enough(selection: SelectedExpression) -> RefusalError:
    return _refuse(
        ExtractVariableCodes.EXPRESSION_NOT_STABLE,
        "Additional occurrences are replaced for a literal (a number, string, bytes, True, False, None, ..., or a "
        "tuple of these) or a name that nothing can rebind; anything else may give another value or object each "
        "time it is evaluated, which allowFewerEvaluations accepts.",
        selection.file,
        selection.expression,
    )


_WHY_A_CHANGE_IS_REFUSED = (
    "This changes something that the expression reads, and can run after the new variable is assigned and before the "
    "last occurrence, which would then get an old value."
)


def _changes_in_the_middle(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
    of_objects_too: bool = False,
    trusts_attributes: bool = False,
) -> list[Location]:
    """What changes a variable that the expression reads, or also an object, and may run between its occurrences.

    That is what is written from the selection's statement to the end of the last statement with an occurrence, or of
    the loop around that statement, and what is written before in a nested function, which may run at any time once it
    exists. With `trusts_attributes`, of the objects only what visibly assigns or deletes an attribute that is read counts.
    """
    file, parents = selection.file, selection.parents
    function = stability.function_scope.node
    start = file.start_offset(stability.statement)
    end = max(
        _end_of_repeated_code(file, parents, stability.statement, one.expression)
        for one in (selection, *additional)
    )
    runs_again = stability.is_in_loop()
    changes = {}
    nodes = list(_assignments_of_variables(stability, selection))
    changes_of_objects: Iterator[ast.AST] = iter(())
    if trusts_attributes:
        changes_of_objects = _visible_changes(stability, selection, additional)
    elif of_objects_too:
        changes_of_objects = _changes_of_objects(stability, selection, additional)
    nodes.extend(
        (node, file.start_offset(node), file.end_offset(node))
        for node in changes_of_objects
    )
    for node, node_start, node_end in nodes:
        if start <= node_start < end or (
            (node_start < end or runs_again)
            and _is_in_nested_function(parents, node, function)
        ):
            changes[node_start] = file.location_of_offsets(node_start, node_end)
    return [changes[offset] for offset in sorted(changes)]


def _changes_of_objects(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
) -> Iterator[ast.AST]:
    """What of the function may change an object that the expression reads, without what runs only after the last
    occurrence was evaluated.
    """
    file = selection.file
    end, runs_after = _end_of_the_middle(stability, selection, additional)
    block = block_containing(selection.parents, stability.statement)
    first = next(i for i, one in enumerate(block) if one is stability.statement)
    return changes_between(
        stability.context,
        file,
        selection.expression,
        [one.expression for one in (selection, *additional)],
        [one for one in block[first:] if file.start_offset(one) < end],
        end,
        runs_after,
    )


def _visible_changes(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
) -> Iterator[ast.AST]:
    """The assignments and deletions of an attribute that the expression reads, without those that run only after the last
    occurrence was evaluated.
    """
    file, function = selection.file, stability.function_scope.node
    end, runs_after = _end_of_the_middle(stability, selection, additional)
    assert isinstance(selection.expression, ast.Attribute)
    for node in visible_changes_of_attributes(
        stability.context,
        stability.bindings.module_of_file(file.path),
        function,
        selection.expression,
    ):
        if _is_in_nested_function(selection.parents, node, function) or (
            id(node) not in runs_after and file.start_offset(node) < end
        ):
            yield node


def _end_of_the_middle(
    stability: _Stability,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
) -> tuple[int, set[int]]:
    """Where the last occurrence ends, or the loop around it, and the `id` of each node before that which runs only after
    it: the calls around it, and the targets of its statement.
    """
    file, parents = selection.file, selection.parents
    last = max((selection, *additional), key=lambda occurrence: occurrence.end)
    statement = statement_of(parents, last.expression)
    runs_after: set[int] = set()
    end = _end_of_repeated_code(file, parents, stability.statement, last.expression)
    is_iterated = getattr(statement, "iter", None) is not None and any(
        node is last.expression for node in ast.walk(statement.iter)
    )
    around = parents[id(statement)] if is_iterated else statement
    if not _is_repeated(parents, stability.statement, around):
        node: ast.AST = last.expression
        while node is not statement:
            node = parents[id(node)]
            runs_after.add(id(node))
        end = last.end
        if isinstance(statement, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = (
                statement.targets
                if isinstance(statement, ast.Assign)
                else [statement.target]
            )
            if not any(last.expression is one for t in targets for one in ast.walk(t)):
                runs_after.update(id(one) for t in targets for one in ast.walk(t))
    return end, runs_after


def _end_of_repeated_code(
    file: SourceFile,
    parents: dict[int, ast.AST],
    statement: ast.stmt,
    occurrence: ast.expr,
) -> int:
    """The end of the occurrence's statement, or of the outermost loop around it in the block of `statement`."""
    around = statement_of(parents, occurrence)
    end = file.end_offset(around)
    block_owner = parents[id(statement)]
    node: ast.AST | None = around
    while node is not None and node is not block_owner:
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            end = file.end_offset(node)
        node = parents.get(id(node))
    return end


def _is_repeated(parents: dict[int, ast.AST], first: ast.stmt, node: ast.AST) -> bool:
    """Whether the node is a loop, or is in one, that starts with the first statement or after it."""
    around: ast.AST | None = node
    while around is not None and around is not parents[id(first)]:
        if isinstance(around, (ast.While, ast.For, ast.AsyncFor)):
            return True
        around = parents.get(id(around))
    return False


def statement_of(parents: dict[int, ast.AST], node: ast.AST) -> ast.stmt:
    while not isinstance(node, ast.stmt):
        node = parents[id(node)]
    return node


def _is_in_nested_function(
    parents: dict[int, ast.AST], node: ast.AST, function: ast.AST
) -> bool:
    parent = parents.get(id(node))
    while parent is not None and parent is not function:
        if isinstance(parent, (*_FUNCTION_NODES, ast.Lambda, ast.GeneratorExp)):
            return True
        parent = parents.get(id(parent))
    return False


def _assignments_of_variables(
    stability: _Stability, selection: SelectedExpression
) -> Iterator[tuple[ast.AST, int, int]]:
    """What the function assigns or deletes of the variables that the expression reads, each with its start and end."""
    file, expression = selection.file, selection.expression
    function = stability.function_scope.node
    module = stability.bindings.module_of_file(file.path)
    first, last = file.start_offset(function), file.end_offset(function)
    for name in ast.walk(expression):
        if not isinstance(name, ast.Name):
            continue
        for read in module.occurrences_of_node(name):
            for symbol in (read.symbol, *read.alternatives):
                for change in stability.bindings.occurrences_of(symbol):
                    if (
                        change.role not in _ROLES_THAT_CHANGE_NO_VALUE
                        and change.file == file.path
                        and first <= change.start_offset < last
                    ):
                        yield change.node, change.start_offset, change.end_offset


def _is_constant_that_python_makes_once(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return isinstance(node.operand, ast.Constant) and type(node.operand.value) in (
            int,
            float,
            complex,
        )
    if isinstance(node, ast.Tuple):
        return all(_is_constant_that_python_makes_once(item) for item in node.elts)
    return False


# --------------------------------------------------------------------------------------------------------------------
# Evaluation order
# --------------------------------------------------------------------------------------------------------------------


class _Stability:
    """Decides whether an expression is stable: evaluating it has no effect, cannot raise, and gives the same value
    before or after any other code of the statement runs.

    Stable are literals, lambdas without defaults, tuples and lists of stable items, and names that are bound and
    that nothing in between can rebind: a local of the function that is assigned before the statement and is never deleted or assigned
    elsewhere, a module global that is bound once before the function's definition, or a builtin that the program
    does not replace.
    """

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        parents: dict[int, ast.AST],
        function_scope: Scope,
        statement: ast.stmt,
    ) -> None:
        self.context = context
        self.bindings: WorkspaceBindings = context.bindings
        self.file = file
        self.parents = parents
        self.function_scope = function_scope
        self.statement = statement

    def is_stable(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Constant) or _is_lambda_without_defaults(node):
            return True
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return isinstance(node.operand, ast.Constant) and type(
                node.operand.value
            ) in (int, float, complex)
        if isinstance(node, (ast.Tuple, ast.List)):
            return all(
                not isinstance(item, ast.Starred) and self.is_stable(item)
                for item in node.elts
            )
        if isinstance(node, ast.Name):
            occurrences = self.bindings.module_of_file(
                self.file.path
            ).occurrences_of_node(node)
            if len(occurrences) != 1 or occurrences[0].alternatives:
                return False
            return self._is_stable_name(occurrences[0])
        return False

    def _may_a_generator_expression_assign(self, symbol: Symbol) -> bool:
        """Whether a `:=` in a generator expression that may exist when the statement runs assigns the local."""
        statement_end = self.file.end_offset(self.statement)
        return any(
            o.role is OccurrenceRole.WRITE
            and is_in_generator_expression(
                o.node, lambda node: self.parents.get(id(node))
            )
            and (o.start_offset < statement_end or self.is_in_loop())
            for o in self.bindings.occurrences_of(symbol)
        )

    def is_in_loop(self) -> bool:
        node: ast.AST = self.statement
        while node is not self.function_scope.node:
            if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                return True
            node = self.parents[id(node)]
        return False

    def _is_stable_name(self, occurrence: Occurrence) -> bool:
        symbol = occurrence.symbol
        if (
            symbol.kind is SymbolKind.BINDING
            and symbol.scope == self.function_scope.path
        ):
            return self._is_local_assigned_before_statement(symbol)
        if symbol.is_module_global and symbol.module == self.file.module_key:
            return self._is_global_bound_once_before_function(symbol)
        if symbol.kind is SymbolKind.BUILTIN:
            return why_name_may_not_be_the_builtin(self.context, occurrence) is None
        return False

    def _is_local_assigned_before_statement(self, symbol: Symbol) -> bool:
        if self._may_a_generator_expression_assign(symbol):
            return False
        occurrences = self.bindings.occurrences_of(symbol)
        for occurrence in occurrences:
            if occurrence.role in (OccurrenceRole.DELETE, OccurrenceRole.EXCEPT_NAME):
                return False
            if occurrence.role in (
                OccurrenceRole.NONLOCAL_DECLARATION,
                OccurrenceRole.GLOBAL_DECLARATION,
            ):
                return False
            if (
                occurrence.role is not OccurrenceRole.READ
                and occurrence.scope is not self.function_scope
            ):
                return False
        if any(
            occurrence.role is OccurrenceRole.PARAMETER for occurrence in occurrences
        ):
            return True
        targets = {id(o.node) for o in occurrences if o.role is OccurrenceRole.WRITE}
        return any(
            isinstance(earlier, ast.Assign)
            and _assigns_one_of(earlier.targets, targets)
            for earlier in self._statements_that_run_before_the_statement()
        ) or _assigns_one_of(self._targets_of_headers_around_the_statement(), targets)

    def _targets_of_headers_around_the_statement(self) -> list[ast.expr]:
        """The targets of each `for` and `with` whose body holds the statement: the body runs only once they are bound."""
        targets: list[ast.expr] = []
        node: ast.AST = self.statement
        while node is not self.function_scope.node:
            parent = self.parents[id(node)]
            is_in_body = any(
                item is node for item in getattr(parent, "body", None) or ()
            )
            if is_in_body and isinstance(parent, (ast.For, ast.AsyncFor)):
                targets.append(parent.target)
            elif is_in_body and isinstance(parent, (ast.With, ast.AsyncWith)):
                targets.extend(
                    item.optional_vars for item in parent.items if item.optional_vars
                )
            node = parent
        return targets

    def _statements_that_run_before_the_statement(self) -> list[ast.stmt]:
        """Earlier statements of each block that contains the statement, up to the function's body."""
        earlier: list[ast.stmt] = []
        node: ast.AST = self.statement
        while node is not self.function_scope.node:
            parent = self.parents[id(node)]
            for _, value in ast.iter_fields(parent):
                if isinstance(value, list) and any(item is node for item in value):
                    earlier.extend(
                        value[: next(i for i, item in enumerate(value) if item is node)]
                    )
            node = parent
        return earlier

    def _is_global_bound_once_before_function(self, symbol: Symbol) -> bool:
        if global_may_be_rebound(self.context, symbol):
            return False
        occurrences = self.bindings.occurrences_of(symbol)
        if any(
            o.role in (OccurrenceRole.DELETE, OccurrenceRole.GLOBAL_DECLARATION)
            for o in occurrences
        ):
            return False
        binding_occurrences = self.bindings.binding_occurrences_of(symbol)
        if (
            len(binding_occurrences) != 1
            or binding_occurrences[0].role not in _GLOBAL_BINDING_ROLES_THAT_RUN_ONCE
        ):
            return False
        binding = binding_occurrences[0]
        if binding.file != self.file.path or binding.scope.parent is not None:
            return False
        module_body = self.file.tree.body
        binding_statement = _top_level_statement_of(self.parents, binding.node)
        function_statement = _top_level_statement_of(
            self.parents, self.function_scope.node
        )
        if binding_statement is None or function_statement is None:
            return False
        if binding.role is OccurrenceRole.WRITE and not (
            isinstance(binding_statement, ast.Assign)
            and _assigns_one_of(binding_statement.targets, {id(binding.node)})
        ):
            return False
        if (
            binding.role is OccurrenceRole.DEFINITION
            and binding.node is not binding_statement
        ):
            return False
        binding_index = next(
            i for i, s in enumerate(module_body) if s is binding_statement
        )
        function_index = next(
            i for i, s in enumerate(module_body) if s is function_statement
        )
        return binding_index < function_index


def _assigns_one_of(targets: list[ast.expr], target_node_ids: set[int]) -> bool:
    """Whether a name among the targets (also inside tuples, lists, and starred targets) is one of the nodes."""
    for target in targets:
        if isinstance(target, ast.Name) and id(target) in target_node_ids:
            return True
        if isinstance(target, (ast.Tuple, ast.List)) and _assigns_one_of(
            target.elts, target_node_ids
        ):
            return True
        if isinstance(target, ast.Starred) and _assigns_one_of(
            [target.value], target_node_ids
        ):
            return True
    return False


def _top_level_statement_of(
    parents: dict[int, ast.AST], node: ast.AST
) -> ast.stmt | None:
    while True:
        parent = parents.get(id(node))
        if parent is None:
            return None
        if isinstance(parent, ast.Module):
            return node if isinstance(node, ast.stmt) else None
        node = parent


# --------------------------------------------------------------------------------------------------------------------
# Edits and their check
# --------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Layout:
    insertion_offset: int
    """Where the new statement is inserted: the start of the statement's line, in the text before the edits."""
    target_offset: int
    """Where the new name is written in the new statement, in the text after the edits."""
    value_offset: int
    """Where the copied selection starts in the new statement, in the text after the edits."""
    inserted_length: int


def _edits(
    workspace: Workspace,
    selection: SelectedExpression,
    statement: ast.stmt,
    additional: list[SelectedExpression],
    new_name: str,
) -> tuple[list[TextEdit], _Layout]:
    file = selection.file
    text = file.text
    statement_offset = file.start_offset(statement)
    line_start = file.line_start_offset(file.position_of_offset(statement_offset).line)
    indentation = text[line_start:statement_offset]
    value = text[selection.start : selection.end]
    spans_lines = "\n" in value or "\r" in value
    opening = ""
    if spans_lines and not is_fully_parenthesized(value):
        opening = "("
        value = f"({value})"
    inserted = f"{indentation}{new_name} = {value}{newline_of(text)}"
    layout = _Layout(
        insertion_offset=line_start,
        target_offset=line_start + len(indentation),
        value_offset=line_start
        + len(indentation)
        + len(new_name)
        + len(" = ")
        + len(opening),
        inserted_length=len(inserted),
    )
    edits = [
        workspace.edit(file.path, line_start, line_start, inserted),
    ]
    for replaced in sorted(
        (selection, *additional), key=lambda occurrence: occurrence.start
    ):
        text_to_write = new_name
        if replaced.start > 0 and ("a" + text[replaced.start - 1]).isidentifier():
            text_to_write = " " + text_to_write
        if replaced.end < len(text) and ("a" + text[replaced.end]).isidentifier():
            text_to_write += " "
        edits.append(
            workspace.edit(file.path, replaced.start, replaced.end, text_to_write)
        )
    return edits, layout


def _check_new_bindings(
    before: WorkspaceBindings,
    after: WorkspaceBindings,
    selection: SelectedExpression,
    additional: list[SelectedExpression],
    layout: _Layout,
    new_symbol: Symbol,
) -> None:
    """The copied names bind as they did, and the new name is one new local, written once and read where replaced."""
    path = selection.file.path

    def failed(message: str) -> RefusalError:
        return RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)

    after_by_start: dict[tuple[int, OccurrenceRole], list[Occurrence]] = {}
    for occurrence in after.occurrences_in_file(path):
        after_by_start.setdefault(
            (occurrence.start_offset, occurrence.role), []
        ).append(occurrence)

    def symbol_in_the_copy(symbol: Symbol) -> Symbol:
        """A parameter of a selected lambda belongs to the scope of the copied lambda."""
        if symbol.module != selection.file.module_key:
            return symbol
        scope = []
        for key in symbol.scope:
            if selection.start <= key.start_offset < selection.end:
                offset_in_selection = key.start_offset - selection.start
                key = replace(
                    key, start_offset=layout.value_offset + offset_in_selection
                )
            scope.append(key)
        return replace(symbol, scope=tuple(scope))

    copied = [
        o
        for o in before.occurrences_in_file(path)
        if selection.start <= o.start_offset and o.end_offset <= selection.end
    ]
    for old in copied:
        new_start = layout.value_offset + (old.start_offset - selection.start)
        candidates = after_by_start.get((new_start, old.role), [])
        if len(candidates) != 1:
            raise failed(f"{old.source_name} in the new assignment has no counterpart.")
        new = candidates[0]
        if (new.symbol, new.alternatives, after.origin_of(new.symbol)) != (
            symbol_in_the_copy(old.symbol),
            tuple(symbol_in_the_copy(symbol) for symbol in old.alternatives),
            symbol_in_the_copy(before.origin_of(old.symbol)),
        ):
            raise failed(
                f"{old.source_name} binds to something else in the new assignment."
            )
    inserted_end = layout.insertion_offset + layout.inserted_length
    inserted_occurrences = [
        o
        for o in after.occurrences_in_file(path)
        if layout.insertion_offset <= o.start_offset < inserted_end
    ]
    if len(inserted_occurrences) != len(copied) + 1:
        raise failed("The new assignment has names that the selection did not have.")
    write = after_by_start.get((layout.target_offset, OccurrenceRole.WRITE), [])
    reads = [
        o for o in after.occurrences_of(new_symbol) if o.role is OccurrenceRole.READ
    ]
    if (
        len(write) != 1
        or write[0].symbol != new_symbol
        or len(reads) != 1 + len(additional)
    ):
        raise failed(
            "The new variable is not one local of the function, written and then read."
        )
    if len(after.occurrences_of(new_symbol)) != 1 + len(reads) or any(
        read.alternatives for read in reads
    ):
        raise failed("The new variable is used somewhere else too.")


def _add_variable_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--new-name", required=True)
    add_options_for_additional_occurrences(
        command,
        "a later occurrence of the same literal or name to replace with the variable; may be repeated",
        "the function",
    )
    command.add_argument(
        "--allow-fewer-evaluations",
        action="store_true",
        help="replace --all or --also occurrences of any expression, which can change what the program does",
    )
    command.add_argument(
        "--allow-attribute-reads",
        action="store_true",
        help="replace --all or --also occurrences of attribute reads such as `item.name`: you vouch that reading them gives "
        "the same value throughout and has no side effects; a visible assignment of the attribute is still refused",
    )
    add_option_for_repeated_truth_tests(command)


def _variable_request_from_command_line(
    location: Location, arguments: argparse.Namespace
) -> ExtractVariableRequest:
    also = additional_occurrences_from_command_line(location, arguments)
    return ExtractVariableRequest(
        location.file,
        location.start,
        location.end,
        arguments.new_name,
        location.selection_pattern,
        also,
        arguments.allow_fewer_evaluations,
        all_occurrences=arguments.all,
        allow_repeated_truth_tests=arguments.allow_repeated_truth_tests,
        allow_attribute_reads=arguments.allow_attribute_reads,
    )


DESCRIPTOR = RefactoringDescriptor(
    name="extract-variable",
    help="assign an expression to a new variable just before its statement",
    location_kind=OverRange("the expression"),
    request_class=ExtractVariableRequest,
    run=extract_variable,
    request_from_options=lambda location, options: ExtractVariableRequest(
        location.file,
        location.start,
        location.end,
        required_name(options, "newName"),
        location.selection_pattern,
        locations_from_json(
            options.get(ADDITIONAL_OCCURRENCES_OPTION, []), location.file
        ),
        allow_fewer_evaluations_from_options(options),
        all_occurrences=true_or_false_option(options, ALL_OCCURRENCES_OPTION),
        allow_repeated_truth_tests=true_or_false_option(
            options, ALLOW_REPEATED_TRUTH_TESTS_OPTION
        ),
        allow_attribute_reads=true_or_false_option(
            options, ALLOW_ATTRIBUTE_READS_OPTION
        ),
    ),
    add_command_line_options=_add_variable_options,
    request_from_command_line=_variable_request_from_command_line,
)
