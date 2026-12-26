"""Conditions that only test local variables of a function, for Introduce Empty Conditional, Remove Empty Conditional, and
Replace Condition with Known Value: evaluating one runs no code of the program and cannot raise, so it can be evaluated once more, or once less.

A condition is made of these tests, `not`, `and`, and `or`:

- `name == literal` and `name != literal`, when the variable holds only values with the builtin equality;
- `name is None` and `name is not None`, and the same with `True`, `False`, and `...`, which run no code for any value;
- `name` alone, when the variable holds only values with the builtin truth;
- with `allowUnprovenBoolean`, any other `name` alone, and `name.attribute` alone, which are assumed to be plain booleans.
"""

from __future__ import annotations

import argparse
import ast
import enum
import functools
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace, find_dynamic_access
from riktigrefactor.independent_expressions import IndependentExpressions
from riktigrefactor.local_variables import (
    DYNAMIC_ACCESS_POSSIBLE,
    is_in_generator_expression,
)
from riktigrefactor.protocol import (
    ALLOW_CUSTOM_EQUALITY_OPTION,
    ALLOW_UNPROVEN_BOOLEAN_OPTION,
    Location,
    RefactoringWarning,
    RefusalError,
)
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol
from riktigrefactor.tested_locals import (
    binding_of_another_value,
    literal_value,
    local_tested_by,
)
from riktigrefactor.workspace import SourceFile

CONDITION_NOT_SUPPORTED = "condition-not-supported"
EQUALITY_NOT_PROVEN = "equality-not-proven"
TRUTH_NOT_PROVEN = "truth-not-proven"
VARIABLE_MAY_CHANGE = "variable-may-change"
VARIABLE_MAY_BE_UNBOUND = "variable-may-be-unbound"
CUSTOM_EQUALITY_WARNING = "custom-equality-assumed"
BOOLEAN_ASSUMED_WARNING = "boolean-assumed"

_SINGLETONS = (type(None), bool, type(Ellipsis))
_OPERATORS_THAT_GIVE_A_BOOL = (ast.Is, ast.IsNot, ast.In, ast.NotIn)


def add_options_that_assume_plain_values(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--allow-custom-equality",
        action="store_true",
        help="go on even if a variable might hold an object with its own __eq__; this can change behavior",
    )
    command.add_argument(
        "--allow-unproven-boolean",
        action="store_true",
        help="assume that a variable or an attribute that is a test by itself, as in `if verbose:`, holds True or False; "
        "this can change behavior",
    )


class Relation(enum.Enum):
    EQUALS = "=="
    IS = "is"
    TRUTH = "truth"


@dataclass(frozen=True)
class LocalTest:
    """`name == value`, `name is value`, or the truth of `name` or `name.attribute`, maybe negated with `!=` or `is not`."""

    name: ast.Name
    relation: Relation
    value: object = None
    is_negated: bool = False
    attribute: str | None = None

    @property
    def text(self) -> str:
        return (
            self.name.id
            if self.attribute is None
            else f"{self.name.id}.{self.attribute}"
        )

    def truth_implied_by(self, other: LocalTest, other_is_true: bool) -> bool | None:
        """What this test gives when the other one, of the same variable with the same value, gives `other_is_true`."""
        if self.relation is not other.relation or self.attribute != other.attribute:
            return None
        other_holds = other_is_true != other.is_negated
        same = self.relation is Relation.TRUTH or (
            self.value is other.value
            if self.relation is Relation.IS
            else self.value == other.value
        )
        if same:
            return other_holds != self.is_negated
        if other_holds:
            return (
                self.is_negated
            )  # a value equal to one literal is unequal to the others
        return None


def local_test(node: ast.expr) -> LocalTest | None:
    if isinstance(node, ast.Name):
        return LocalTest(node, Relation.TRUTH)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return LocalTest(node.value, Relation.TRUTH, attribute=node.attr)
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1):
        return None
    left, [operator], [right] = node.left, node.ops, node.comparators
    if isinstance(operator, (ast.Eq, ast.NotEq)):
        for name, literal in ((left, right), (right, left)):
            is_literal, value = literal_value(literal)
            if isinstance(name, ast.Name) and is_literal:
                return LocalTest(
                    name, Relation.EQUALS, value, isinstance(operator, ast.NotEq)
                )
    if isinstance(operator, (ast.Is, ast.IsNot)):
        for name, literal in ((left, right), (right, left)):
            if (
                isinstance(name, ast.Name)
                and isinstance(literal, ast.Constant)
                and isinstance(literal.value, _SINGLETONS)
            ):
                return LocalTest(
                    name, Relation.IS, literal.value, isinstance(operator, ast.IsNot)
                )
    return None


def tests_in(condition: ast.expr) -> Iterator[ast.expr]:
    """The parts of a condition that `not`, `and`, and `or` combine."""
    if isinstance(condition, ast.BoolOp):
        for value in condition.values:
            yield from tests_in(value)
    elif isinstance(condition, ast.UnaryOp) and isinstance(condition.op, ast.Not):
        yield from tests_in(condition.operand)
    else:
        yield condition


def not_supported(location: Location | None) -> RefusalError:
    return RefusalError(
        CONDITION_NOT_SUPPORTED,
        "The condition is not made only of `name == literal` and `name != literal` (an int, bool, str, or None), "
        "`name is None`, `name is not None`, and `name`, with `not`, `and`, and `or`. Anything else may run code, "
        "raise, or give another result the next time.",
        location,
        "For an attribute or another expression, make every condition read one local first, with Extract Variable.",
    )


def _attribute_not_supported(test: LocalTest, location: Location) -> RefusalError:
    if test.attribute is not None and test.attribute.startswith("__"):
        return not_supported(location)
    return RefusalError(
        CONDITION_NOT_SUPPORTED,
        f"{test.text} is an attribute, so reading it may run code, raise, or give another value the next time.",
        location,
        "Make every condition read one local first, with Extract Variable; or, if it always holds True or False and "
        "reading it runs no code, set the option "
        f"{ALLOW_UNPROVEN_BOOLEAN_OPTION}, which changes behavior where that is wrong.",
    )


class ConditionsOnLocals:
    """Proves what a condition needs of the variables that it tests."""

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        allow_custom_equality: bool,
        allow_unproven_boolean: bool = False,
    ) -> None:
        self.context = context
        self.file = file
        self.allow_custom_equality = allow_custom_equality
        self.allow_unproven_boolean = allow_unproven_boolean
        self.warnings: list[RefactoringWarning] = []
        self._checked: dict[tuple[Symbol, Relation, str | None], None] = {}

    def symbol_of(self, test: LocalTest) -> Symbol:
        return local_tested_by(
            self.context, self.file, test.name, self.file.location_of_node(test.name)
        )

    def check_has_no_effect(self, test: LocalTest) -> Symbol:
        """Refuses unless testing the variable, once it is bound, runs no code of the program and cannot raise."""
        if test.attribute is not None and (
            not self.allow_unproven_boolean or test.attribute.startswith("__")
        ):
            raise _attribute_not_supported(test, self.file.location_of_node(test.name))
        symbol = self.symbol_of(test)
        key = symbol, test.relation, test.attribute
        if key in self._checked:
            return symbol
        self._checked[key] = None
        for _, description, location in find_dynamic_access(self.context, [symbol]):
            raise RefusalError(
                DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may read or assign the variable by its spelling.",
                location,
            )
        self._check_nothing_else_binds(symbol, test)
        if test.relation is Relation.EQUALS:
            self._check_equality(symbol, test)
        elif test.attribute is not None:
            self._assume_boolean(test)
        elif test.relation is Relation.TRUTH:
            self._check_truth(symbol, test)
        return symbol

    def check_is_bound(self, test: LocalTest) -> None:
        if IndependentExpressions(self.context).is_stable_name(self.file, test.name):
            return
        raise RefusalError(
            VARIABLE_MAY_BE_UNBOUND,
            f"{test.name.id} is not certainly assigned where the condition would be evaluated, so testing it there "
            "might raise.",
            self.file.location_of_node(test.name),
        )

    def occurrences_of(self, symbol: Symbol) -> list[Occurrence]:
        return [
            occurrence
            for occurrence in self.context.bindings.occurrences
            if occurrence.symbol == symbol or symbol in occurrence.alternatives
        ]

    def _check_nothing_else_binds(self, symbol: Symbol, test: LocalTest) -> None:
        for occurrence in self.occurrences_of(symbol):
            if occurrence.role is OccurrenceRole.READ:
                continue
            file = self.context.file(occurrence.file)
            if occurrence.scope.path == symbol.scope and not is_in_generator_expression(
                occurrence.node,
                functools.partial(self.context.parents.of, file),
            ):
                continue
            raise RefusalError(
                VARIABLE_MAY_CHANGE,
                f"A nested function, class, or generator expression binds or declares {test.name.id}, so any call "
                "could change it.",
                self.file.location_of_node(occurrence.node),
            )

    def _check_equality(self, symbol: Symbol, test: LocalTest) -> None:
        if self._is_always(symbol, _has_builtin_equality_and_truth):
            return
        if not self.allow_custom_equality:
            raise RefusalError(
                EQUALITY_NOT_PROVEN,
                f"{test.name.id} is bound other than by `name = literal` (an int, bool, str, or None), so it might "
                "hold an object whose __eq__ has effects, raises, gives something other than a bool, or changes its "
                "answer.",
                self.file.location_of_node(test.name),
                "To go on anyway, which changes behavior if the variable holds such an object, set the option "
                f"{ALLOW_CUSTOM_EQUALITY_OPTION}.",
            )
        self.warnings.append(
            RefactoringWarning(
                CUSTOM_EQUALITY_WARNING,
                f"{test.name.id} is assumed to have the builtin equality of the literals; if it holds an object with "
                "an __eq__ or __ne__ of its own, the program may behave differently.",
                self.file.location_of_node(test.name),
            )
        )

    def _check_truth(self, symbol: Symbol, test: LocalTest) -> None:
        if self._is_always(symbol, _has_builtin_equality_and_truth):
            return
        if self.allow_unproven_boolean:
            self._assume_boolean(test)
            return
        raise RefusalError(
            TRUTH_NOT_PROVEN,
            f"{test.name.id} is bound other than by a literal, `not`, `is`, or `in`, so it might hold an object, such "
            "as a list, whose truth can change, or whose __bool__ or __len__ runs code.",
            self.file.location_of_node(test.name),
            "If it always holds True or False, set the option "
            f"{ALLOW_UNPROVEN_BOOLEAN_OPTION}, which changes behavior where that is wrong.",
        )

    def _assume_boolean(self, test: LocalTest) -> None:
        what = f"{test.text} is assumed to hold True or False"
        if test.attribute is not None:
            what += ", to exist, and to run no code when it is read"
        self.warnings.append(
            RefactoringWarning(
                BOOLEAN_ASSUMED_WARNING,
                f"{what}; if that is wrong, the program may behave differently.",
                self.file.location_of_node(test.name),
            )
        )

    def _is_always(
        self, symbol: Symbol, is_expected: Callable[[ast.expr], bool]
    ) -> bool:
        occurrences = self.occurrences_of(symbol)
        return binding_of_another_value(self.context, occurrences, is_expected) is None


def _has_builtin_equality_and_truth(value: ast.expr) -> bool:
    """An int, bool, str, or None: a literal, or an operation that gives a bool for any operands."""
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not):
        return True
    if isinstance(value, ast.Compare):
        return len(value.ops) == 1 and isinstance(
            value.ops[0], _OPERATORS_THAT_GIVE_A_BOOL
        )
    return literal_value(value)[0]
