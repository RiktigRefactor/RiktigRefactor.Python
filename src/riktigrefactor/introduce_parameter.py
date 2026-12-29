"""Introduce Parameter: turns an expression of a function into a parameter, and passes the expression at every call.

See docs/introduce-parameter.md. The expression is one that may be evaluated anywhere, such as a literal, or one that the
function evaluates once and before everything else it does, so that evaluating it as the last argument is the same.
"""

from __future__ import annotations

import argparse
import ast
import copy
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TypeVar, Union

from riktigrefactor import newer_syntax, syntax_trees
from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.extract_variable import (
    ExtractVariableCodes,
    _check_expression_can_stand_alone,
    _evaluated_before_in_statement,
)
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.inline_function import (
    _FRAME_ATTRIBUTES,
    FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME,
)
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.names_of_test_frameworks import pytest_gives_arguments_to
from riktigrefactor.new_local_name import (
    NewLocalNameCodes,
    check_name_is_unused_in_function,
    check_new_local_name,
)
from riktigrefactor.own_scope import FUNCTIONS, nodes_of_the_scope
from riktigrefactor.parentheses import in_place_of
from riktigrefactor.protocol import (
    USE_DEFAULT_VALUE_OPTION,
    IntroduceParameterRequest,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    OverRange,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.rename import _all_calls_of_function_if_known, _WhyCallsAreNotTraced
from riktigrefactor.reorder_parameters import (
    _bound_arguments,
    _check_function,
    _check_text_of_call_is_not_visible,
    _Function,
    _parameters_with_defaults,
    _Signature,
)
from riktigrefactor.reordered_lists import significant_characters
from riktigrefactor.repeated_truth_tests import operand_whose_test_may_be_seen
from riktigrefactor.selected_expression import SelectedExpression, selected_expression
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    BINDING_ROLES,
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    is_fully_parenthesized,
    lines_of_statement,
    newline_of,
    statement_fills_its_lines,
)
from riktigrefactor.suspect_calls import suspect_used_by
from riktigrefactor.truth_tests import may_be_tested_by_jumps
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class IntroduceParameterCodes:
    """The refusal codes of Introduce Parameter (see refusal-codes.md)."""

    INVALID_IDENTIFIER = NewLocalNameCodes.INVALID_IDENTIFIER
    NAME_ALREADY_USED = NewLocalNameCodes.NAME_ALREADY_USED
    STATEMENT_NOT_SUPPORTED = ExtractVariableCodes.STATEMENT_NOT_SUPPORTED
    EXPRESSION_NOT_EXTRACTABLE = ExtractVariableCodes.EXPRESSION_NOT_EXTRACTABLE
    EVALUATED_CONDITIONALLY = ExtractVariableCodes.EVALUATED_CONDITIONALLY
    EVALUATION_ORDER_CHANGES = ExtractVariableCodes.EVALUATION_ORDER_CHANGES
    TRUTH_TEST_COUNT_CHANGES = ExtractVariableCodes.TRUTH_TEST_COUNT_CHANGES
    FUNCTION_NOT_SUPPORTED = "function-not-supported"
    EXPRESSION_USES_LOCAL = "expression-uses-local"
    NAME_DIFFERS_AT_CALL = "name-differs-at-call"
    ARGUMENT_NOT_REPEATABLE = "argument-not-repeatable"
    DEFAULT_VALUE_NOT_IMMUTABLE = "default-value-not-immutable"
    CALLS_NOT_TRACED = "calls-not-traced"
    CALL_NOT_ANALYZABLE = "call-not-analyzable"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


_Codes = IntroduceParameterCodes
_Node = TypeVar("_Node", bound=ast.AST)
_FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_STRINGS_WITH_SOURCE_TEXT = tuple(
    getattr(ast, name)
    for name in ("JoinedStr", "TemplateStr", "FormattedValue", "Interpolation")
    if hasattr(ast, name)
)
_TYPE_SYNTAX = {"TypeAlias", "TypeVar", "ParamSpec", "TypeVarTuple"}
_PARTS_OF_A_MOVABLE_EXPRESSION = (
    ast.Name, ast.Constant, ast.Attribute, ast.Subscript, ast.Slice, ast.Call, ast.keyword, ast.Starred,
    ast.UnaryOp, ast.BinOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Tuple, ast.List, ast.Set, ast.Dict,
    ast.expr_context, ast.operator, ast.unaryop, ast.boolop, ast.cmpop,
)  # fmt: skip
_LOGGING_METHODS = {
    "critical", "debug", "error", "exception", "fatal", "info", "log", "warn", "warning",
}  # fmt: skip
_FUNCTIONS_THAT_REPORT_THEIR_FRAME = SuspectPaths(
    "traceback.extract_stack",
    "traceback.format_stack",
    "traceback.print_stack",
    "traceback.walk_stack",
    "warnings.warn",
    *(f"logging.{name}" for name in _LOGGING_METHODS),
)
_USE_THE_DEFAULT_VALUE = (
    f"The option {USE_DEFAULT_VALUE_OPTION} makes the literal the default value of the parameter, so that no call has "
    "to change."
)


@dataclass(frozen=True)
class _NewArgument:
    """The expression as one call passes it."""

    file: SourceFile
    call: ast.Call
    text: str
    is_named: bool


@experimental_refactoring
def introduce_parameter(
    request: IntroduceParameterRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    check_new_local_name(request.new_name)
    selection = selected_expression(request.file, request.start, request.end, workspace)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    refactoring = _IntroduceParameter(context, selection, request)
    edits, expected = refactoring.edits()
    new_workspace = verify_edits(workspace, edits, edited_regions_are_rewritten=True)
    refactoring.check_result(new_workspace, expected)
    return Success(workspace.root_text, tuple(edits), refactoring.warnings())


class _IntroduceParameter:
    def __init__(
        self,
        context: AnalyzedWorkspace,
        selection: SelectedExpression,
        request: IntroduceParameterRequest,
    ) -> None:
        self.context = context
        self.file = selection.file
        self.selection = selection
        self.expression = selection.expression
        self.new_name = request.new_name
        self.has_default = request.use_default_value
        self.expressions = IndependentExpressions(context)
        self.module = context.bindings.module_of_file(self.file.path)
        self.node = self._function_around_the_selection()
        self.symbol = next(
            occurrence.symbol
            for occurrence in self.module.occurrences_of_node(self.node)
            if occurrence.role is OccurrenceRole.DEFINITION
        )
        self.path = self.module.existing_scope_of(self.node).path
        self.signature = _Signature.of(self.node.args)
        self._check_function_is_supported()
        self.assignment = self._assignment_that_the_parameter_replaces()
        self._check_new_name()
        _check_expression_can_stand_alone(self.file, self.expression)
        self._check_truth_is_tested_as_often()
        self.may_be_evaluated_anywhere = is_immutable_literal(self.expression) or (
            isinstance(self.expression, ast.Name)
            and self._is_defined_outside_functions(self.expression)
            and self._is_stable(self.expression)
        )
        if not self.may_be_evaluated_anywhere:
            for node in ast.walk(self.expression):
                self._check_part(node)
            self._check_is_evaluated_first()
        self.arguments: list[_NewArgument] = []
        if self.has_default:
            self._check_default_value()
        else:
            self.arguments = self._new_arguments()

    def _location(self, node: ast.AST) -> Location:
        return self.file.location_of_node(node)

    # ---- the function ----------------------------------------------------------------------------------------

    def _function_around_the_selection(self) -> _FunctionNode:
        child: ast.AST = self.expression
        parent = self.selection.parents.get(id(child))
        while parent is not None:
            why = _why_no_parameter_can_stand_in(parent, child)
            if why is not None:
                raise RefusalError(
                    _Codes.EXPRESSION_NOT_EXTRACTABLE,
                    f"The selection is {why}.",
                    self._location(self.expression),
                )
            if isinstance(parent, FUNCTIONS) and any(
                child is statement for statement in parent.body
            ):
                return parent
            child, parent = parent, self.selection.parents.get(id(parent))
        raise RefusalError(
            _Codes.STATEMENT_NOT_SUPPORTED,
            "The selection is not in the body of a function defined with def.",
            self._location(self.expression),
        )

    def _check_function_is_supported(self) -> None:
        arguments = self.node.args
        if arguments.vararg is not None or arguments.kwarg is not None:
            raise RefusalError(
                _Codes.FUNCTION_NOT_SUPPORTED,
                "The function has *args or **kwargs, which could take the new argument.",
                self._location(self.node),
            )
        for decorator in self.node.decorator_list:
            if not (self.has_default and self._only_says_how_it_is_bound(decorator)):
                raise RefusalError(
                    _Codes.FUNCTION_NOT_SUPPORTED,
                    "The function has a decorator, which may look at its parameters or call it.",
                    self._location(decorator),
                )

    def _only_says_how_it_is_bound(self, decorator: ast.expr) -> bool:
        return (
            isinstance(decorator, ast.Name)
            and decorator.id in ("staticmethod", "classmethod")
            and self._occurrence(decorator).symbol.kind is SymbolKind.BUILTIN
        )

    def _assignment_that_the_parameter_replaces(self) -> ast.Assign | None:
        """`tax = 1.25`, first in the body, with the value selected, as Replace Parameter with Value leaves it."""
        statements = self._statements_after_the_docstring()
        first = statements[0] if statements else None
        if not (
            isinstance(first, ast.Assign)
            and first.value is self.expression
            and len(first.targets) == 1
            and isinstance(first.targets[0], ast.Name)
            and first.targets[0].id == self.new_name
        ):
            return None
        occurrences = self.module.occurrences_of_node(first.targets[0])
        is_local = len(occurrences) == 1 and occurrences[0].symbol.scope == self.path
        if not is_local or self.new_name in self.signature.names:
            return None
        if not statement_fills_its_lines(self.file, first):
            raise RefusalError(
                _Codes.STATEMENT_NOT_SUPPORTED,
                "Other code is in the line of the assignment that the parameter replaces.",
                self._location(first),
            )
        return first

    def _statements_after_the_docstring(self) -> list[ast.stmt]:
        has_docstring = ast.get_docstring(self.node, clean=False) is not None
        return self.node.body[1:] if has_docstring else self.node.body

    def _check_new_name(self) -> None:
        if self.assignment is None:
            check_name_is_unused_in_function(self.file, self.node, self.new_name)
        parameter = Symbol(
            SymbolKind.BINDING, self.file.module_key, self.path, self.new_name
        )
        for _, description, where in find_dynamic_access(self.context, [parameter]):
            raise RefusalError(
                _Codes.DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may see the new parameter by its spelling.",
                where,
            )

    # ---- the expression --------------------------------------------------------------------------------------

    def _check_truth_is_tested_as_often(self) -> None:
        """`if a and b:` tests `a` once; as an argument it is tested, and `if new:` tests the `a` that it kept again."""
        operand = operand_whose_test_may_be_seen(
            self.context, self.file, self.expression
        )
        if operand is not None and may_be_tested_by_jumps(
            self.expression, lambda node: self.selection.parents.get(id(node))
        ):
            raise RefusalError(
                _Codes.TRUTH_TEST_COUNT_CHANGES,
                f"As an argument, `{self.file.text_of(operand)}` would be tested for truth twice where it decides the "
                "condition, and it is not proven to be a bool or another plain value.",
                self._location(self.expression),
                "Select one operand of the condition.",
            )

    def _is_stable(self, expression: ast.AST) -> bool:
        return is_immutable_literal(expression) or (
            isinstance(expression, ast.Name)
            and self.expressions.is_stable_name(self.file, expression)
        )

    def _occurrence(self, name: ast.Name) -> Occurrence:
        occurrences = self.module.occurrences_of_node(name)
        if len(occurrences) != 1 or occurrences[0].alternatives:
            raise RefusalError(
                _Codes.EXPRESSION_NOT_EXTRACTABLE,
                f"What {name.id} means here is not certain.",
                self._location(name),
            )
        return occurrences[0]

    def _is_defined_outside_functions(self, name: ast.Name) -> bool:
        symbol = self._occurrence(name).symbol
        return symbol.is_module_global or symbol.kind is not SymbolKind.BINDING

    def _parameter_read_by(self, name: ast.Name) -> str | None:
        symbol = self._occurrence(name).symbol
        is_parameter = (
            symbol.kind is SymbolKind.BINDING
            and symbol.scope == self.path
            and symbol.name in self.signature.names
        )
        return symbol.name if is_parameter else None

    def _check_part(self, node: ast.AST) -> None:
        def not_extractable(why: str) -> RefusalError:
            return RefusalError(
                _Codes.EXPRESSION_NOT_EXTRACTABLE,
                why,
                self._location(node if hasattr(node, "lineno") else self.expression),
            )

        if not isinstance(node, _PARTS_OF_A_MOVABLE_EXPRESSION):
            raise not_extractable(
                f"The selection contains {type(node).__name__}, which a caller cannot evaluate in its place."
            )
        spelled = getattr(node, "attr", getattr(node, "id", getattr(node, "arg", None)))
        if spelled and spelled.startswith("__") and not spelled.endswith("__"):
            raise not_extractable(
                f"{spelled} is a private name, which means something else outside its class."
            )
        if isinstance(node, ast.Attribute) and node.attr in _FRAME_ATTRIBUTES:
            raise not_extractable(f".{node.attr} may see the function that it runs in.")
        suspect = suspect_used_by(
            self.context, self.file, node, FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME
        )
        if isinstance(node, ast.Name) and node.id == "__class__":
            suspect = node.id
        if suspect is not None:
            raise not_extractable(f"{suspect} sees the function that it runs in.")
        if self._reports_the_frame_it_runs_in(node):
            raise not_extractable(
                "This call reports the function and the line that it runs in, which would be those of the caller."
            )
        if not isinstance(node, ast.Name):
            return
        symbol = self._occurrence(node).symbol
        origin = self.context.bindings.origin_of(symbol)
        if {node.id, origin.name} & _FRAME_ATTRIBUTES:
            raise not_extractable(f"{node.id} sees the function that it runs in.")
        if self._parameter_read_by(node) is not None:
            self._check_parameter_still_has_its_argument(node, symbol)
        elif not self._is_defined_outside_functions(node):
            raise RefusalError(
                _Codes.EXPRESSION_USES_LOCAL,
                f"{node.id} is a local variable of the function, or of one around it, which the callers do not have.",
                self._location(node),
                "Select an expression that includes how the variable gets its value, or inline the variable first.",
            )

    def _reports_the_frame_it_runs_in(self, node: ast.AST) -> bool:
        """`warnings.warn`, which shows a warning once for each line, `logging.info` and `logger.info`, which can log the
        name of the function, and `traceback.print_stack`.
        """
        if suspect_used_by(
            self.context, self.file, node, _FUNCTIONS_THAT_REPORT_THEIR_FRAME
        ):
            return True
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            return False
        origin = origin_of_expression(self.context, self.file, node.func)
        is_from_outside = origin is not None and origin.kind is SymbolKind.EXTERNAL
        return not is_from_outside and node.func.attr in _LOGGING_METHODS

    def _check_parameter_still_has_its_argument(
        self, name: ast.Name, symbol: Symbol
    ) -> None:
        for other in self.context.bindings.occurrences_of(symbol):
            is_assigned = (
                other.role in BINDING_ROLES or other.role is OccurrenceRole.DELETE
            ) and other.role is not OccurrenceRole.PARAMETER
            if is_assigned and other.start_offset < self.selection.end:
                raise RefusalError(
                    _Codes.EXPRESSION_USES_LOCAL,
                    f"The parameter {name.id} is assigned before the selection, so it may not be the call's argument.",
                    self.file.location_of_offsets(other.start_offset, other.end_offset),
                )

    def _check_is_evaluated_first(self) -> None:
        """Once in each call, and before everything else that the body does and that could be seen."""
        evaluated_before, statement = _evaluated_before_in_statement(
            self.file, self.selection.parents, self.expression
        )
        if isinstance(self.node, ast.AsyncFunctionDef) or any(
            isinstance(node, (ast.Yield, ast.YieldFrom))
            for node in nodes_of_the_scope(self.node.body)
        ):
            raise RefusalError(
                _Codes.EVALUATION_ORDER_CHANGES,
                "The function is a generator or async, so its body runs later than the call.",
                self._location(self.node),
            )
        if self.selection.parents.get(id(statement)) is not self.node:
            raise RefusalError(
                _Codes.EVALUATED_CONDITIONALLY,
                "The selection is in a branch, a loop, or another block, so a call may not evaluate it exactly once.",
                self._location(self.expression),
            )
        for earlier in self._statements_after_the_docstring():
            if earlier is statement:
                break
            if not self._does_nothing_that_can_be_seen(earlier):
                raise self._runs_before(earlier)
        for expression in evaluated_before:
            if not self._is_stable(expression):
                raise self._runs_before(expression)

    def _runs_before(self, node: ast.AST) -> RefusalError:
        return RefusalError(
            _Codes.EVALUATION_ORDER_CHANGES,
            "This runs before the selection, which would run first as an argument of the call; and one of the two may "
            "do something that the other sees.",
            self._location(node),
            "Move the selection to a statement at the start of the function first, if that is safe.",
        )

    def _does_nothing_that_can_be_seen(self, statement: ast.stmt) -> bool:
        if isinstance(statement, ast.Pass):
            return True
        return (
            isinstance(statement, ast.Assign)
            and self._is_stable(statement.value)
            and all(
                isinstance(target, ast.Name)
                and self._occurrence(target).symbol.scope == self.path
                and target.id not in self.signature.names
                for target in statement.targets
            )
        )

    # ---- a default value -------------------------------------------------------------------------------------

    def _check_default_value(self) -> None:
        if not is_immutable_literal(self.expression):
            raise RefusalError(
                _Codes.DEFAULT_VALUE_NOT_IMMUTABLE,
                "Python evaluates a default value once, when it defines the function, so it must be a number, a "
                "string, True, False, None, or a tuple of these.",
                self._location(self.expression),
            )
        for file, call in self._calls_that_may_pass_the_new_argument():
            raise RefusalError(
                _Codes.CALL_NOT_ANALYZABLE,
                "This call passes an argument that the function does not take, and that the new parameter would take.",
                file.location_of_node(call),
            )

    def _calls_that_may_pass_the_new_argument(
        self,
    ) -> Iterator[tuple[SourceFile, ast.Call]]:
        names = {self.node.name}
        if self.symbol.scope and self.symbol.scope[-1].kind is ScopeKind.CLASS:
            around = self.selection.parents.get(id(self.node))
            names.add(getattr(around, "name", self.node.name))
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, "attr", getattr(node.func, "id", None))
                    in names
                    and any(keyword.arg == self.new_name for keyword in node.keywords)
                ):
                    yield file, node
        calls = _all_calls_of_function_if_known(self.context, self.node)
        if not isinstance(calls, _WhyCallsAreNotTraced):
            for file, call in calls:
                if len(call.args) > len(self.signature.positional):
                    yield file, call

    # ---- the calls -------------------------------------------------------------------------------------------

    @property
    def _is_keyword_only(self) -> bool:
        has_keyword_only = bool(self.signature.keyword_only)
        return has_keyword_only or (
            not self.has_default and bool(self.signature.with_default)
        )

    def _new_arguments(self) -> list[_NewArgument]:
        calls = _all_calls_of_function_if_known(self.context, self.node)
        if isinstance(calls, _WhyCallsAreNotTraced):
            is_literal = is_immutable_literal(self.expression)
            raise RefusalError(
                _Codes.CALLS_NOT_TRACED,
                f"Not every call of {self.node.name} can be found, because {calls.description}.",
                calls.location or self._location(self.node),
                _USE_THE_DEFAULT_VALUE if is_literal else None,
            )
        if pytest_gives_arguments_to(self.context, self.file, self.node):
            raise RefusalError(
                RefusalCodes.RUNTIME_PROTOCOL_NAME,
                f"pytest may run {self.node.name} because of its name, and would look for a fixture with the name of the "
                "new parameter.",
                self._location(self.node),
                _USE_THE_DEFAULT_VALUE
                if is_immutable_literal(self.expression)
                else None,
            )
        _check_function(self.context, _Function(self.file, self.node, self.symbol))
        return [self._new_argument(file, call) for file, call in calls]

    def _new_argument(self, file: SourceFile, call: ast.Call) -> _NewArgument:
        _check_text_of_call_is_not_visible(self.context, file, call)
        bound, why = _bound_arguments(call, self.signature)
        if bound is None:
            pass
        elif any(node is call for node in ast.walk(self.expression)):
            why = "The selection has a call of the function itself in it."
        elif (
            len(call.args) == 1
            and isinstance(call.args[0], ast.GeneratorExp)
            and file.end_offset(call.args[0]) == file.end_offset(call)
        ):
            why = "The only argument is a generator expression, which needs parentheses of its own beside another one."
        if bound is None or why:
            raise RefusalError(
                _Codes.CALL_NOT_ANALYZABLE, why, file.location_of_node(call)
            )
        text = self.file.text[self.selection.start : self.selection.end]
        if not self.may_be_evaluated_anywhere:
            text = self._text_with_arguments(file, call, dict(bound))
        return _NewArgument(
            file,
            call,
            self._as_an_argument(text),
            self._is_keyword_only or bool(call.keywords),
        )

    def _as_an_argument(self, text: str) -> str:
        needs_parentheses = isinstance(self.expression, ast.Tuple)
        if needs_parentheses and not is_fully_parenthesized(text):
            return f"({text})"
        return text

    def _text_with_arguments(
        self, file: SourceFile, call: ast.Call, bound: dict[str, ast.expr]
    ) -> str:
        """The text of the selection, with the call's arguments in place of the parameters."""
        start = self.selection.start
        text = self.file.text[start : self.selection.end]
        reads = [
            (node, name)
            for node in ast.walk(self.expression)
            if isinstance(node, ast.Name)
            for name in (self._parameter_read_by(node),)
            if name is not None
        ]
        reads.sort(key=lambda read: self.file.start_offset(read[0]), reverse=True)
        for read, name in reads:
            value_file, value = self._argument_that_can_be_repeated(
                file, call, bound, name
            )
            parent = self.selection.parents[id(read)]
            if read is not self.expression and _python_warns_about(value, read, parent):
                raise RefusalError(
                    _Codes.ARGUMENT_NOT_REPEATABLE,
                    f"Python would warn about the expression with this call's literal in place of {name}.",
                    file.location_of_node(call),
                    "Extract the argument to a variable first.",
                )
            new = value_file.text_of(value)
            if isinstance(value, ast.Tuple) and not is_fully_parenthesized(new):
                new = f"({new})"
            if read is not self.expression:
                new = in_place_of(self.file, read, parent, value, new)
            text = (
                text[: self.file.start_offset(read) - start]
                + new
                + text[self.file.end_offset(read) - start :]
            )
        return text

    def _argument_that_can_be_repeated(
        self,
        file: SourceFile,
        call: ast.Call,
        bound: dict[str, ast.expr],
        name: str,
    ) -> tuple[SourceFile, ast.expr]:
        value = bound.get(name)
        if value is None:
            default = next(
                default
                for parameter, default in _parameters_with_defaults(self.node.args)
                if parameter.arg == name
            )
            if default is not None and is_immutable_literal(default):
                return self.file, default
            raise RefusalError(
                _Codes.ARGUMENT_NOT_REPEATABLE,
                f"The call leaves out {name}, whose default value is not a literal.",
                file.location_of_node(call),
            )
        if is_immutable_literal(value) or (
            isinstance(value, ast.Name)
            and self.expressions.is_stable_name(file, value)
            and not any(_assigns(argument, value.id) for argument in bound.values())
        ):
            return file, value
        raise RefusalError(
            _Codes.ARGUMENT_NOT_REPEATABLE,
            f"The selection reads {name}, so this argument would be evaluated twice, and it is not a literal or a "
            "variable that keeps its value.",
            file.location_of_node(value),
            "Extract the argument to a variable first.",
        )

    # ---- the edits -------------------------------------------------------------------------------------------

    def edits(self) -> tuple[list[TextEdit], _ExpectedTrees]:
        expected = _ExpectedTrees(self.context.workspace)
        parameter, default = self.new_name, None
        if self.has_default:
            default = self.expression
            value = self._as_an_argument(
                self.file.text[self.selection.start : self.selection.end]
            )
            parameter = f"{self.new_name}={value}"
        if self._is_keyword_only and not self.signature.keyword_only:
            parameter = f"*, {parameter}"
        edits = [self._edit_of_signature(parameter), self._edit_of_body()]
        expected.add_parameter(
            self.file, self.node, self.new_name, self._is_keyword_only, default
        )
        if self.assignment is not None:
            expected.remove_statement(self.file, self.node, self.assignment)
        else:
            expected.replace(
                self.file, self.expression, ast.Name(self.new_name, ast.Load())
            )
        for argument in self.arguments:
            edits.append(self._edit_of_call(argument))
            expected.add_argument(argument, self.new_name)
        edits.sort(key=lambda edit: (edit.file, edit.start))
        return edits, expected

    def _edit_of_signature(self, parameter: str) -> TextEdit:
        file, node = self.file, self.node
        type_parameters = getattr(node, "type_params", None)
        after_name = (
            file.end_offset(type_parameters[-1])
            if type_parameters
            else file.start_offset(node)
        )
        end_of_header = file.start_offset(node.body[0])
        opening = _first(file.text, after_name, end_of_header, "(")
        ends = [
            file.end_offset(part)
            for pair in _parameters_with_defaults(node.args)
            for part in pair
            if part is not None
        ]
        start = max(ends, default=opening + 1)
        characters = list(significant_characters(file.text, start, end_of_header))
        closing = next(
            position
            for position, following in zip(characters, characters[1:])
            if file.text[position] == ")" and file.text[following] in ":-"
        )
        return self._edit_adding(file, opening, start, closing, parameter, bool(ends))

    def _edit_of_call(self, argument: _NewArgument) -> TextEdit:
        file, call = argument.file, argument.call
        closing = file.end_offset(call) - 1
        written = [
            *call.args,
            *(keyword.value for keyword in call.keywords),
        ]
        opening = _first(file.text, file.end_offset(call.func), closing, "(")
        start = max((file.end_offset(one) for one in written), default=opening + 1)
        text = argument.text
        if argument.is_named:
            text = f"{self.new_name}={text}"
        return self._edit_adding(file, opening, start, closing, text, bool(written))

    def _edit_adding(
        self,
        file: SourceFile,
        opening: int,
        after_last: int,
        closing: int,
        item: str,
        has_others: bool,
    ) -> TextEdit:
        """Adds the item at the end of a list in parentheses; in a line of its own where the last one has that and ends
        with a comma.
        """
        text, workspace = file.text, self.context.workspace
        if not has_others:
            return workspace.edit(file.path, opening + 1, opening + 1, item)
        between = list(significant_characters(text, after_last, closing))
        comma = between.pop() if between and text[between[-1]] == "," else None
        end = between[-1] + 1 if between else after_last
        line = file.position_of_offset(end).line
        line_start = file.line_start_offset(line)
        if (
            comma is not None
            and line_start > opening
            and file.position_of_offset(comma).line == line
            and file.position_of_offset(closing).line > line
        ):
            last = text[line_start:end]
            indentation = last[: len(last) - len(last.lstrip())]
            next_line = file.line_start_offset(line + 1)
            new_line = f"{indentation}{item},{newline_of(text)}"
            return workspace.edit(file.path, next_line, next_line, new_line)
        return workspace.edit(file.path, end, end, f", {item}")

    def _edit_of_body(self) -> TextEdit:
        file, workspace = self.file, self.context.workspace
        if self.assignment is not None:
            if len(self.node.body) > 1:
                start, end = lines_of_statement(file, self.assignment)
                return workspace.edit(file.path, start, end, "")
            start = file.start_offset(self.assignment)
            end = file.end_offset(self.assignment)
            return workspace.edit(file.path, start, end, "pass")
        start, end = self.selection.start, self.selection.end
        new = self.new_name
        if start > 0 and ("a" + file.text[start - 1]).isidentifier():
            new = f" {new}"
        if end < len(file.text) and ("a" + file.text[end]).isidentifier():
            new = f"{new} "
        return workspace.edit(file.path, start, end, new)

    # ---- the result ------------------------------------------------------------------------------------------

    def check_result(self, new_workspace: Workspace, expected: _ExpectedTrees) -> None:
        """The files changed as intended, and each name in a new argument means what it meant in the function."""
        new_values = expected.check(new_workspace)
        new_context = AnalyzedWorkspace(new_workspace, analyze_workspace(new_workspace))
        new_expressions = IndependentExpressions(new_context)
        names_of_the_expression = {
            node.id: node
            for node in ast.walk(self.expression)
            if isinstance(node, ast.Name) and self._parameter_read_by(node) is None
        }
        for argument in self.arguments:
            new_file = new_workspace.file(argument.file.path)
            passed = [
                *argument.call.args,
                *(keyword.value for keyword in argument.call.keywords),
            ]
            names_of_the_call = {one.id for one in passed if isinstance(one, ast.Name)}
            for node in ast.walk(new_values[id(argument)]):
                if not isinstance(node, ast.Name):
                    continue
                old = names_of_the_expression.get(node.id)
                if old is None and node.id in names_of_the_call:
                    continue
                if old is None or not self._means_the_same(
                    old, new_context, new_expressions, new_file, node
                ):
                    raise RefusalError(
                        _Codes.NAME_DIFFERS_AT_CALL,
                        f"{node.id} may mean something else at this call than in the function, or nothing.",
                        argument.file.location_of_node(argument.call),
                        "Import the name in that file, or rename what hides it.",
                    )

    def _means_the_same(
        self,
        old: ast.Name,
        new_context: AnalyzedWorkspace,
        new_expressions: IndependentExpressions,
        new_file: SourceFile,
        new: ast.Name,
    ) -> bool:
        before = self._occurrence(old).symbol
        module = new_context.bindings.module_of_file(new_file.path)
        found = module.occurrences_of_node(new)
        if len(found) != 1 or found[0].alternatives:
            return False
        after = found[0].symbol
        is_same_variable = after == before and (
            after.is_module_global or new_file.path == self.file.path
        )
        if is_same_variable and not self.may_be_evaluated_anywhere:
            return True  # and it is read at the same time
        if not new_expressions.is_stable_name(new_file, new):
            return False
        if is_same_variable:
            return True
        origin = _origin_for_good(self.context, self.expressions, before)
        return (
            origin is not None
            and self.expressions.is_stable_name(self.file, old)
            and origin == _origin_for_good(new_context, new_expressions, after)
        )

    def warnings(self) -> tuple[RefactoringWarning, ...]:
        if self.has_default:
            return ()
        return tuple(
            warnings_about(self.context, self.symbol, "would not pass the new argument")
        )


def _origin_for_good(
    context: AnalyzedWorkspace, expressions: IndependentExpressions, symbol: Symbol
) -> Symbol | None:
    """What the name of an import is, if that is the same whenever the import ran."""
    chain = context.bindings.alias_chain(symbol)
    if any(
        one.is_module_global and not expressions.is_bound_once_for_good(one)
        for one in chain
    ):
        return None
    origin = chain[-1]
    is_member = origin.kind is SymbolKind.EXTERNAL and bool(origin.name)
    if is_member and _may_be_replaced(context, origin.name):
        return None
    return origin


def _may_be_replaced(context: AnalyzedWorkspace, name: str) -> bool:
    """`time.time = fake`, or a string for `mock.patch`, between the imports of two files."""
    ends_with_name = re.compile(rf"(?:^|\.){re.escape(name)}$")
    return any(
        (
            isinstance(node, ast.Attribute)
            and node.attr == name
            and not isinstance(node.ctx, ast.Load)
        )
        or (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and ends_with_name.search(node.value)
        )
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
    )


def _why_no_parameter_can_stand_in(parent: ast.AST, child: ast.AST) -> str | None:
    if isinstance(parent, _STRINGS_WITH_SOURCE_TEXT):
        return "inside an f-string or template string, which can show its source text"
    if isinstance(parent, newer_syntax.pattern):
        return "in a match pattern, where a name is not a value"
    if child in (getattr(parent, "annotation", None), getattr(parent, "returns", None)):
        return "in an annotation"
    if type(parent).__name__ in _TYPE_SYNTAX:
        return "in a type, which is evaluated later"
    if isinstance(parent, ast.Expr) and isinstance(child, ast.Constant):
        return "a whole statement, whose value nobody gets"
    return None


def _assigns(expression: ast.expr, name: str) -> bool:
    return any(
        isinstance(node, newer_syntax.NamedExpr) and node.target.id == name
        for node in ast.walk(expression)
    )


def _python_warns_about(value: ast.expr, read: ast.Name, parent: ast.AST) -> bool:
    """Whether some version of Python has a `SyntaxWarning` for the literal in the place of the name, as for `5()`, `5[0]`
    and `x is 5`; not every version has, so this does not ask the running one.
    """
    if not is_immutable_literal(value):
        return False
    if isinstance(parent, ast.Call):
        return parent.func is read
    if isinstance(parent, ast.Subscript):
        return parent.value is read
    is_a_singleton = isinstance(value, ast.Constant) and (
        value.value is None or value.value is Ellipsis or isinstance(value.value, bool)
    )
    return (
        isinstance(parent, ast.Compare)
        and any(isinstance(operator, (ast.Is, ast.IsNot)) for operator in parent.ops)
        and not is_a_singleton
    )


def _first(text: str, start: int, end: int, character: str) -> int:
    return next(
        position
        for position in significant_characters(text, start, end)
        if text[position] == character
    )


class _ExpectedTrees:
    """The syntax trees of the files that change, with exactly the intended changes."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace
        self.trees: dict[str, ast.Module] = {}
        self._copies = MatchingNodes()
        self._replacements: dict[int, ast.AST] = {}
        self._new_arguments: dict[int, ast.AST] = {}

    def _copy_of(self, file: SourceFile, node: _Node) -> _Node:
        if file.path not in self.trees:
            tree = self.workspace.file(file.path).tree
            self.trees[file.path] = self._copies.add_copy_of(tree)
        return self._copies.of(node)

    def add_parameter(
        self,
        file: SourceFile,
        function: _FunctionNode,
        name: str,
        is_keyword_only: bool,
        default: ast.expr | None,
    ) -> None:
        arguments = self._copy_of(file, function).args
        parameter = ast.arg(name, None)
        default = copy.deepcopy(default)
        if is_keyword_only:
            arguments.kwonlyargs.append(parameter)
            arguments.kw_defaults.append(default)
        else:
            arguments.args.append(parameter)
            if default is not None:
                arguments.defaults.append(default)

    def remove_statement(
        self, file: SourceFile, function: _FunctionNode, statement: ast.stmt
    ) -> None:
        body = self._copy_of(file, function).body
        body.remove(self._copy_of(file, statement))
        if not body:
            body.append(ast.Pass())

    def replace(self, file: SourceFile, node: ast.AST, new: ast.AST) -> None:
        self._replacements[id(self._copy_of(file, node))] = new

    def add_argument(self, argument: _NewArgument, name: str) -> None:
        call = self._copy_of(argument.file, argument.call)
        [statement] = syntax_trees.parse(f"_ = ({argument.text}\n)\n").body
        value = statement.value
        if argument.is_named:
            call.keywords.append(ast.keyword(name, value))
        else:
            call.args.append(value)
        self._new_arguments[id(argument)] = value

    def check(self, new_workspace: Workspace) -> dict[int, ast.AST]:
        """Refuses any other change; gives the new argument of each call, by the argument's `id`, as it is in the new files."""
        counterparts: dict[int, ast.AST] = {}
        for path, tree in self.trees.items():
            _replace_nodes(tree, self._replacements)
            new_tree = new_workspace.file(path).tree
            if syntax_trees.dump(tree) != syntax_trees.dump(new_tree):
                raise RefusalError(
                    RefusalCodes.INTERNAL_VERIFICATION_FAILED,
                    f"{path} changed in a way other than adding the parameter and its arguments.",
                )
            for one, other in zip(ast.walk(tree), ast.walk(new_tree)):
                counterparts[id(one)] = other
        return {key: counterparts[id(v)] for key, v in self._new_arguments.items()}


def _replace_nodes(tree: ast.AST, replacements: dict[int, ast.AST]) -> None:
    class Replacer(ast.NodeTransformer):
        def visit(self, node: ast.AST) -> ast.AST:
            return self.generic_visit(replacements.get(id(node), node))

    Replacer().visit(tree)


def _add_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--new-name", required=True)
    command.add_argument(
        "--use-default-value",
        action="store_true",
        help="give the parameter the literal as its default value, and leave every call as it is",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="introduce-parameter",
    help="turn an expression of a function into a parameter, and pass it at every call",
    location_kind=OverRange("the expression"),
    request_class=IntroduceParameterRequest,
    run=introduce_parameter,
    request_from_options=lambda location, options: IntroduceParameterRequest(
        location.file,
        location.start,
        location.end,
        required_name(options, "newName"),
        location.selection_pattern,
        use_default_value=true_or_false_option(options, USE_DEFAULT_VALUE_OPTION),
    ),
    add_command_line_options=_add_options,
    request_from_command_line=lambda location, arguments: IntroduceParameterRequest(
        location.file,
        location.start,
        location.end,
        arguments.new_name,
        location.selection_pattern,
        use_default_value=arguments.use_default_value,
    ),
)
