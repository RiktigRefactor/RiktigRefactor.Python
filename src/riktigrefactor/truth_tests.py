"""Where CPython tests an expression's truth by jumping, so that moving the expression changes how often it tests.

In `if a and b:` CPython tests `a` once and jumps. In `r = a and b` it tests `a` and, when `a` is false, keeps it as
the value, so `if r:` tests `a` a second time. A user-defined `__bool__` or `__len__` sees the difference. The same
holds for a chained comparison, whose value can be the object one of its comparisons returned, and for `not` and a
conditional expression around either.
"""

import ast
from typing import Callable, Union

from riktigrefactor import newer_syntax
from riktigrefactor.target_python import Target

ParentOf = Callable[[ast.AST], Union[ast.AST, None]]


def is_compiled_to_jumps_when_tested(node: ast.AST) -> bool:
    """Whether CPython compiles the expression differently when only its truth is needed.

    These are the kinds that CPython's `codegen_jump_if` handles itself: `and` and `or`, a chained comparison, and
    `not` or a conditional expression whose operand or branch is one of them.
    """
    if isinstance(node, ast.BoolOp):
        return True
    if isinstance(node, ast.Compare):
        return len(node.ops) > 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return is_compiled_to_jumps_when_tested(node.operand)
    if isinstance(node, ast.IfExp):
        return is_compiled_to_jumps_when_tested(
            node.body
        ) or is_compiled_to_jumps_when_tested(node.orelse)
    return False


def may_be_tested_by_jumps(node: ast.AST, parent_of: ParentOf) -> bool:
    """Whether the value at this place may be only tested for truth, which CPython compiles as jumps.

    The test of an `if`, `elif`, `while`, `assert`, conditional expression, comprehension condition, or match guard;
    a branch of a conditional expression in such a place; and, as a precaution, any operand of `and`, `or`, or `not`.
    """
    parent = parent_of(node)
    if isinstance(parent, (ast.If, ast.While, ast.Assert)):
        return parent.test is node
    if isinstance(parent, ast.IfExp):
        return parent.test is node or may_be_tested_by_jumps(parent, parent_of)
    if isinstance(parent, ast.comprehension):
        return any(condition is node for condition in parent.ifs)
    if isinstance(parent, newer_syntax.match_case):
        return parent.guard is node
    if isinstance(parent, ast.BoolOp):
        return True
    return isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not)


def truth_tests_would_change(
    value: ast.expr, place: ast.AST, parent_of: ParentOf
) -> bool:
    """Whether evaluating `value` as a value, where `place` is, would test an operand's truth a different number of
    times than evaluating it in that place itself.
    """
    return is_compiled_to_jumps_when_tested(value) and may_be_tested_by_jumps(
        place, parent_of
    )


def nesting_would_change_truth_tests(
    target: Target, operands: "list[ast.expr]"
) -> bool:
    """Whether `if a and b:` and `if a:` with `if b:` inside it may test an operand a different number of times.

    Since Python 3.7, the compiler jumps on each operand in both. Before that, it makes a value of `a and b` and tests
    it again, unless an optimization of the bytecode finds that it can jump, which depends on how long the code is. To
    test a bool or a constant again has no effect.
    """
    if target.may_test_operands_again:
        *others, last = operands
        return not (
            all(_is_bool_or_constant(operand) for operand in others)
            and (_is_bool_or_constant(last) or not _has_a_value_tested_again(last))
        )
    return False


def negating_would_change_truth_tests(target: Target, condition: ast.expr) -> bool:
    """Whether `if condition:` and `if not condition:` may test an operand a different number of times.

    Before Python 3.7, `not` keeps the compiler from jumping on the operands of `and` and `or`, also in a branch of a
    conditional expression: it tests the value that they give once more.
    """
    if target.may_test_operands_again:
        if isinstance(condition, ast.BoolOp):
            return nesting_would_change_truth_tests(target, condition.values)
        if isinstance(condition, ast.Compare):
            return False
        return _has_a_value_tested_again(
            condition
        ) and is_compiled_to_jumps_when_tested(condition)
    return False


def _is_bool_or_constant(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.BoolOp):
        return all(_is_bool_or_constant(value) for value in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _has_a_value_tested_again(node.operand)
    return (
        isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and isinstance(node.ops[0], (ast.Is, ast.IsNot, ast.In, ast.NotIn))
    )


def _has_a_value_tested_again(node: ast.expr) -> bool:
    return not _is_bool_or_constant(node) and (
        isinstance(node, ast.IfExp) or is_compiled_to_jumps_when_tested(node)
    )
