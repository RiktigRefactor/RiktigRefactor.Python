"""Extract Generator: moves statements that yield into a nested generator function, called with `yield from`.

It is Extract Non-capturing Lambda / IIFE for statements, which also accepts `yield`; see docs/extract-generator.md.
"""

from __future__ import annotations

import ast
import builtins
from collections.abc import Iterator, Sequence

from riktigrefactor.extract_iife import Extraction, Plan
from riktigrefactor.own_scope import children_in_the_scope
from riktigrefactor.protocol import (
    ExtractGeneratorRequest,
    Result,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import OverRange, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import SymbolKind
from riktigrefactor.workspace import Workspace


class ExtractGeneratorCodes:
    """The refusal codes of Extract Generator, besides those of Extract Non-capturing Lambda / IIFE (see refusal-codes.md)."""

    NOT_STATEMENTS_OF_A_GENERATOR = "not-statements-of-a-generator"
    NO_YIELD_IN_SELECTION = "no-yield-in-selection"
    YIELD_INSIDE_TRY_OR_WITH = "yield-inside-try-or-with"
    ENCLOSING_VARIABLE_COULD_CHANGE = "enclosing-variable-could-change"


_TRY_NODES: tuple[type[ast.Try | ast.TryStar], ...] = (
    ast.Try,
    *([ast.TryStar] if hasattr(ast, "TryStar") else []),
)
_TRY_AND_WITH_NODES = (*_TRY_NODES, ast.With, ast.AsyncWith)
_OWN_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


class _GeneratorExtraction(Extraction):
    ACCEPTS_RETURN_AT_THE_END_OF_THE_FUNCTION = False

    def check_yield(self) -> None:
        pass

    def call_of_generated_function(self, name: str, arguments: str) -> str:
        return f"yield from {name}({arguments})"

    def plan(self) -> Plan:
        for symbol in {*self.reads, *self.writes}:
            if symbol.scope != self.scope.path:
                raise self.refuse(
                    ExtractGeneratorCodes.ENCLOSING_VARIABLE_COULD_CHANGE,
                    f"{self.spelling(symbol)} belongs to an enclosing function, which can assign it while the generator "
                    "is suspended; passing it would keep the old value.",
                )
        return super().plan()

    def check_generator_preconditions(self) -> None:
        if not self.is_statements:
            raise self.refuse(
                ExtractGeneratorCodes.NOT_STATEMENTS_OF_A_GENERATOR,
                "Select whole statements.",
            )
        node = self.parents.get(id(self.selection.statements[0]))
        while not isinstance(node, (*_OWN_SCOPE_NODES, ast.Module)):
            if isinstance(node, _TRY_AND_WITH_NODES):
                raise self.refuse(
                    ExtractGeneratorCodes.YIELD_INSIDE_TRY_OR_WITH,
                    "The selection is inside a try or with statement, which could see exceptions and closing differently.",
                )
            node = self.parents.get(id(node))
        if not isinstance(node, ast.FunctionDef):
            raise self.refuse(
                ExtractGeneratorCodes.NOT_STATEMENTS_OF_A_GENERATOR,
                "The statements are not in a function defined with def (yield from is not allowed in an async function).",
            )
        selected = [
            inner
            for statement in self.selection.statements
            for inner in _nodes_of_the_same_scope(statement)
        ]
        if not any(isinstance(inner, (ast.Yield, ast.YieldFrom)) for inner in selected):
            raise self.refuse(
                ExtractGeneratorCodes.NO_YIELD_IN_SELECTION,
                "The selection does not yield.",
            )
        for inner in selected:
            if self._could_swallow_closing(inner):
                raise self.refuse(
                    ExtractGeneratorCodes.YIELD_INSIDE_TRY_OR_WITH,
                    "A with statement, an except clause that can catch GeneratorExit, or a finally clause that ends "
                    "with a jump or yields itself, surrounds a yield: "
                    "after `yield from`, closing the generator would no longer continue past it.",
                )

    def _could_swallow_closing(self, node: ast.AST) -> bool:
        if isinstance(node, (ast.With, ast.AsyncWith)):
            return _yields(node.body)
        if not isinstance(node, _TRY_NODES):
            return False
        if node.finalbody and _yields([*node.body, *node.handlers, *node.orelse]):
            if _yields(node.finalbody) or _may_jump_out(node.finalbody):
                return True
        return _yields(node.body) and not all(
            self._catches_only_exceptions(handler.type) for handler in node.handlers
        )

    def _catches_only_exceptions(self, caught: ast.expr | None) -> bool:
        """True for builtin subclasses of Exception, which GeneratorExit is not."""
        if isinstance(caught, ast.Tuple):
            return all(
                self._catches_only_exceptions(element) for element in caught.elts
            )
        if not isinstance(caught, ast.Name):
            return False
        occurrences = self.module.occurrences_of_node(caught)
        if not occurrences or occurrences[0].symbol.kind is not SymbolKind.BUILTIN:
            return False
        value = getattr(builtins, caught.id, None)
        return isinstance(value, type) and issubclass(value, Exception)


def _nodes_of_the_same_scope(node: ast.AST) -> Iterator[ast.AST]:
    yield node
    if isinstance(node, _COMPREHENSION_NODES):
        # The rest belongs to the comprehension, which Python 3.7 lets yield by itself.
        yield from _nodes_of_the_same_scope(node.generators[0].iter)
        return
    for child in children_in_the_scope(node):
        yield from _nodes_of_the_same_scope(child)


def _may_jump_out(statements: list[ast.stmt]) -> bool:
    """A `return`, or a `break` or `continue` of a loop around the statements, which discards an exception in flight."""
    for statement in statements:
        if isinstance(statement, (ast.Return, ast.Break, ast.Continue)):
            return True
        if isinstance(statement, _OWN_SCOPE_NODES):
            continue
        for _, block in ast.iter_fields(statement):
            if not isinstance(block, list):
                continue
            inner = [
                s
                for child in block
                for s in (
                    [child]
                    if isinstance(child, ast.stmt)
                    else getattr(child, "body", [])
                )
                if isinstance(s, ast.stmt)
            ]
            is_loop_body = isinstance(
                statement, (ast.For, ast.AsyncFor, ast.While)
            ) and (block is statement.body)
            if is_loop_body:
                if any(
                    isinstance(node, ast.Return)
                    for s in inner
                    for node in _nodes_of_the_same_scope(s)
                ):
                    return True
            elif _may_jump_out(inner):
                return True
    return False


def _yields(statements: Sequence[ast.AST]) -> bool:
    return any(
        isinstance(node, (ast.Yield, ast.YieldFrom))
        for statement in statements
        for node in _nodes_of_the_same_scope(statement)
    )


@experimental_refactoring
def extract_generator(request: ExtractGeneratorRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    extraction = _GeneratorExtraction(request, workspace)
    extraction.check_generator_preconditions()
    return extraction.extract()


DESCRIPTOR = RefactoringDescriptor(
    name="extract-generator",
    help="move statements that yield into a nested generator",
    location_kind=OverRange("the statements"),
    request_class=ExtractGeneratorRequest,
    run=extract_generator,
)
