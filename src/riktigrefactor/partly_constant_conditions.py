"""Takes constant operands out of `and`, `or`, and `not` in the condition of an `if`, for Simplify Constant Condition.

Only the truth of such a condition is used, so `a and True` and `a` are the same there, though their values differ. So
this never looks into other expressions, such as the arguments of a call or the operands of a comparison.
"""

from __future__ import annotations

import ast
import tokenize
from collections.abc import Callable
from dataclasses import dataclass, field

from riktigrefactor import newer_syntax
from riktigrefactor.parentheses import has_line_break
from riktigrefactor.protocol import RefusalError
from riktigrefactor.reindentation import end_of_lines, tokens_with_layout
from riktigrefactor.source_statements import is_fully_parenthesized
from riktigrefactor.target_python import Target
from riktigrefactor.truth_tests import nesting_would_change_truth_tests
from riktigrefactor.workspace import SourceFile


class PartlyConstantConditionCodes:
    TRUTH_TEST_COUNT_CHANGES = "truth-test-count-changes"


_NEED_PARENTHESES_AS_OPERANDS = (
    ast.BoolOp,
    ast.IfExp,
    ast.Lambda,
    newer_syntax.NamedExpr,
    ast.Yield,
    ast.YieldFrom,
)
_TOKENS_WITHOUT_MEANING = (
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
)


@dataclass(frozen=True)
class SimplerCondition:
    tree: ast.expr
    text: str
    """The source text, without parentheses around it."""


@dataclass
class ConditionSimplifier:
    target: Target
    file: SourceFile
    constant_truth: Callable[[ast.expr], bool | None]
    """The truth of an expression that is made only of literals; None for any other."""
    dropped: list[ast.expr] = field(default_factory=list)
    """The operands that go away and are not constant: they never run."""

    def simplified(self, node: ast.expr) -> SimplerCondition | bool:
        """The truth of the condition where literals decide it, without evaluating anything else; else its shorter form,
        whose tree is `node` itself when there is none.
        """
        truth = self.constant_truth(node)
        if truth is not None:
            return truth
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            operand = self.simplified(node.operand)
            if isinstance(operand, bool):
                return not operand
            if operand.tree is not node.operand:
                text = _as_operand(operand)
                return SimplerCondition(
                    ast.UnaryOp(ast.Not(), operand.tree), f"not {text}"
                )
        if isinstance(node, ast.BoolOp):
            return self._of_operands(node)
        return self._unchanged(node)

    def _unchanged(self, node: ast.expr) -> SimplerCondition:
        start, end = self.file.start_offset(node), self.file.end_offset(node)
        return SimplerCondition(node, self.file.text[start:end])

    def _of_operands(self, node: ast.BoolOp) -> SimplerCondition | bool:
        decisive = isinstance(node.op, ast.Or)
        kept: list[tuple[int, SimplerCondition]] = []
        drops_after_a_kept_operand = False
        for index, value in enumerate(node.values):
            operand = self.simplified(value)
            if operand is decisive:
                self.dropped += [
                    later
                    for later in node.values[index + 1 :]
                    if self.constant_truth(later) is None
                ]
                if not kept:
                    return decisive
                kept.append((index, self._unchanged(value)))
                break
            if not isinstance(operand, bool):
                kept.append((index, operand))
            elif kept:
                drops_after_a_kept_operand = True
        if not kept:
            return not decisive
        if [operand.tree for _, operand in kept] == node.values:
            return self._unchanged(node)
        if drops_after_a_kept_operand and nesting_would_change_truth_tests(
            self.target, node.values
        ):
            raise RefusalError(
                PartlyConstantConditionCodes.TRUTH_TEST_COUNT_CHANGES,
                "Python before 3.7 may test an operand for truth a different number of times.",
                self.file.location_of_node(node),
            )
        if len(kept) == 1:
            return kept[0][1]
        return SimplerCondition(
            ast.BoolOp(node.op, [operand.tree for _, operand in kept]),
            self._joined(node, kept),
        )

    def _joined(
        self, node: ast.BoolOp, kept: list[tuple[int, SimplerCondition]]
    ) -> str:
        """The operands that stay, each with the source text between it and the operand before it."""
        spans = [self._span_with_parentheses(value) for value in node.values]
        text = ""
        for position, (index, operand) in enumerate(kept):
            start, end = spans[index]
            if position > 0:
                text = _next_to(text, self.file.text[spans[index - 1][1] : start])
            is_unchanged = operand.tree is node.values[index]
            operand_text = (
                self.file.text[start:end] if is_unchanged else _as_operand(operand)
            )
            text = _next_to(text, operand_text)
        return text

    def _span_with_parentheses(self, node: ast.expr) -> tuple[int, int]:
        """An operand of `and` or `or` is next to an operator, so parentheses on both sides of it are its own."""
        return span_with_parentheses(self.file, node)


def span_with_parentheses(file: SourceFile, node: ast.expr) -> tuple[int, int]:
    """The span of the expression with every pair of parentheses right around it, also with comments inside them."""
    tokens = [
        (token.string, _offset(file, token.start), _offset(file, token.end))
        for token in tokens_with_layout(file.text)
        if token.type not in _TOKENS_WITHOUT_MEANING
    ]
    start, end = file.start_offset(node), file.end_offset(node)
    before = [token for token in tokens if token[2] <= start]
    after = [token for token in tokens if token[1] >= end]
    for (opening, opening_start, _), (closing, _, closing_end) in zip(
        reversed(before), after
    ):
        if (opening, closing) != ("(", ")"):
            break
        start, end = opening_start, closing_end
    return start, end


def _offset(file: SourceFile, position: tuple[int, int]) -> int:
    line, column = position
    return end_of_lines(file, line) + column


def _as_operand(operand: SimplerCondition) -> str:
    """The text as an operand of `and`, `or`, or `not`."""
    needs_parentheses = isinstance(operand.tree, _NEED_PARENTHESES_AS_OPERANDS) or (
        has_line_break(operand.text) and not is_fully_parenthesized(operand.text)
    )
    return f"({operand.text})" if needs_parentheses else operand.text


def _next_to(text: str, following: str) -> str:
    """The two texts, with a space where the last word of one would run into the first word of the other."""
    if text and following:
        if (text[-1].isalnum() or text[-1] == "_") and (
            following[0].isalnum() or following[0] == "_"
        ):
            return f"{text} {following}"
    return text + following
