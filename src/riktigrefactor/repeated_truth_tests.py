"""Whether the truth of the operands of a condition can be tested twice, for refactorings that name a condition.

`if a and b:` tests `a` once, by jumping. After `both = a and b`, `if both:` tests once more the operand that decided. That
can only be seen where the operand's `__bool__` or `__len__` is code of the program, or a library's.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.plain_values import holds_only_plain_values, is_plain_value
from riktigrefactor.protocol import (
    ALLOW_REPEATED_TRUTH_TESTS_OPTION,
    RefactoringWarning,
)
from riktigrefactor.semantics import ScopeKind, SymbolKind
from riktigrefactor.workspace import SourceFile

TRUTH_TESTED_AGAIN_WARNING = "truth-tested-again"
SUGGESTION_TO_ALLOW_REPEATED_TRUTH_TESTS = (
    "If testing it twice makes no difference, as for a comparison of numbers, set the option "
    f"{ALLOW_REPEATED_TRUTH_TESTS_OPTION}."
)
_OPERATORS_THAT_GIVE_A_BOOL = (ast.Is, ast.IsNot, ast.In, ast.NotIn)
_BUILTINS_THAT_GIVE_A_BOOL = {
    "all",
    "any",
    "bool",
    "callable",
    "hasattr",
    "isinstance",
    "issubclass",
}


def operand_whose_test_may_be_seen(
    context: AnalyzedWorkspace, file: SourceFile, condition: ast.expr
) -> ast.expr | None:
    """The first operand whose truth is tested once more when the condition is a value, unless testing it runs no code of the
    program and always gives the same; None when there is no such operand.
    """
    for operand in _operands_tested_again(condition):
        if not _has_builtin_truth(context, file, operand):
            return operand
    return None


def truth_tested_again(file: SourceFile, operand: ast.expr) -> RefactoringWarning:
    return RefactoringWarning(
        TRUTH_TESTED_AGAIN_WARNING,
        "Where this operand decides the condition, its truth is now tested twice; if testing it runs code, or its "
        "answer can change in between, the program may behave differently.",
        file.location_of_node(operand),
    )


def _operands_tested_again(condition: ast.expr) -> Iterator[ast.expr]:
    """What CPython tests more often in `value = condition` with `if value:` than in `if condition:`."""
    if isinstance(condition, ast.BoolOp):
        *others, last = condition.values
        for operand in others:
            yield from _operands_tested_again(operand)
            yield from _possible_values(operand)
        yield from _operands_tested_again(last)
    elif isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
        yield from _operands_tested_again(condition.operand)
    elif isinstance(condition, ast.IfExp):
        yield from _operands_tested_again(condition.body)
        yield from _operands_tested_again(condition.orelse)
    elif isinstance(condition, ast.Compare) and len(condition.ops) > 1:
        yield condition


def _possible_values(expression: ast.expr) -> Iterator[ast.expr]:
    """The expressions of which one gives the value of the whole."""
    if isinstance(expression, ast.BoolOp):
        for operand in expression.values:
            yield from _possible_values(operand)
    elif isinstance(expression, ast.IfExp):
        yield from _possible_values(expression.body)
        yield from _possible_values(expression.orelse)
    else:
        yield expression


def _has_builtin_truth(
    context: AnalyzedWorkspace, file: SourceFile, expression: ast.expr
) -> bool:
    """Whether the value is certainly of an immutable builtin type, such as `bool`."""
    if isinstance(expression, ast.Compare) and all(
        isinstance(operator, _OPERATORS_THAT_GIVE_A_BOOL) for operator in expression.ops
    ):
        return True
    if isinstance(expression, ast.Call):
        return _is_builtin_that_gives_a_bool(context, file, expression.func)
    return is_plain_value(expression, lambda name: _is_plain_name(context, file, name))


def _is_builtin_that_gives_a_bool(
    context: AnalyzedWorkspace, file: SourceFile, callee: ast.expr
) -> bool:
    if not isinstance(callee, ast.Name) or callee.id not in _BUILTINS_THAT_GIVE_A_BOOL:
        return False
    [occurrence, *others] = context.bindings.module_of_file(
        file.path
    ).occurrences_of_node(callee)
    return (
        not others
        and occurrence.symbol.kind is SymbolKind.BUILTIN
        and IndependentExpressions(context).is_stable_name(file, callee)
    )


def _is_plain_name(
    context: AnalyzedWorkspace, file: SourceFile, name: ast.Name
) -> bool:
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(name)
    if len(occurrences) != 1 or occurrences[0].alternatives:
        return False
    symbol = occurrences[0].symbol
    return (
        symbol.kind is SymbolKind.BINDING
        and bool(symbol.scope)
        and symbol.scope[-1].kind is ScopeKind.FUNCTION
        and occurrences[0].scope.path == symbol.scope
        and holds_only_plain_values(context, file, symbol)
        and next(iter(find_dynamic_access(context, [symbol])), None) is None
    )
