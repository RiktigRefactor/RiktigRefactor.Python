"""Expressions whose value is certainly of an immutable builtin type, so that nothing happens when it is freed."""

from __future__ import annotations

import ast
from collections.abc import Callable, Container

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.literals import is_immutable_literal
from riktigrefactor.semantics import OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_COMPARISONS_GIVING_BOOL = (ast.Is, ast.IsNot, ast.In, ast.NotIn)


def is_plain_value(node: ast.expr, is_plain_name: Callable[[ast.Name], bool]) -> bool:
    """A number, string, bytes, bool, None, `...`, or a tuple of these; never an object of a class that may have
    `__del__`, such as a subclass of `str`.
    """

    def is_plain(inner: ast.expr) -> bool:
        return is_plain_value(inner, is_plain_name)

    if is_immutable_literal(node):
        return True
    if isinstance(node, ast.Name):
        return is_plain_name(node)
    if isinstance(node, ast.Tuple):
        return all(is_plain(element) for element in node.elts)
    if isinstance(node, ast.JoinedStr):
        # A single field gives what __format__ returned, which can be of a subclass of str.
        return len(node.values) != 1 or isinstance(node.values[0], ast.Constant)
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, ast.Not) or is_plain(node.operand)
    if isinstance(node, ast.BinOp):
        return is_plain(node.left) and is_plain(node.right)
    if isinstance(node, ast.BoolOp):
        return all(is_plain(value) for value in node.values)
    if isinstance(node, ast.IfExp):
        return is_plain(node.body) and is_plain(node.orelse)
    if isinstance(node, ast.Compare):
        return (
            len(node.ops) == 1 and isinstance(node.ops[0], _COMPARISONS_GIVING_BOOL)
        ) or all(is_plain(operand) for operand in (node.left, *node.comparators))
    return False


def holds_only_plain_values(
    context: AnalyzedWorkspace,
    file: SourceFile,
    variable: Symbol,
    targets_to_skip: Container[int] = (),
) -> bool:
    """Whether every binding of the variable of a function is an assignment of a plain value, apart from the targets whose
    `id` is given.
    """
    module = context.bindings.module_of_file(file.path)
    checked: set[Symbol] = set()

    def is_plain(symbol: Symbol) -> bool:
        if symbol in checked:
            return True  # its bindings are checked once, and one that is not plain decides for all
        checked.add(symbol)
        return all(
            binding.role is OccurrenceRole.ANNOTATION_ONLY
            or id(binding.node) in targets_to_skip
            or assigns_a_plain_value(binding.node)
            for binding in context.bindings.binding_occurrences_of(symbol)
        )

    def assigns_a_plain_value(target: ast.AST) -> bool:
        statement = context.parents.of(file, target)
        if isinstance(statement, ast.Assign):
            return any(
                other is target for other in statement.targets
            ) and is_plain_value(statement.value, is_plain_name)
        return (
            isinstance(statement, (ast.AugAssign, ast.AnnAssign))
            and statement.target is target
            and statement.value is not None
            and is_plain_value(statement.value, is_plain_name)
        )

    def is_plain_name(name: ast.Name) -> bool:
        occurrences = module.occurrences_of_node(name)
        return (
            len(occurrences) == 1
            and not occurrences[0].alternatives
            and occurrences[0].symbol.kind is SymbolKind.BINDING
            and occurrences[0].symbol.scope == variable.scope
            and is_plain(occurrences[0].symbol)
        )

    return is_plain(variable)
