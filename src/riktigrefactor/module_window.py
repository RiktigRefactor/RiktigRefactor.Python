"""Which code of a module may run a use of a name before the statement that defines the name."""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor import newer_syntax
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.semantics import SymbolKind
from riktigrefactor.workspace import SourceFile

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


def code_that_may_use_before(
    context: AnalyzedWorkspace,
    file: SourceFile,
    uses: list[ast.Name],
    definition: ast.stmt,
) -> ast.AST | None:
    """The first code of the module, up to the end of `definition`, that may run one of the uses.

    A function may run one when it has one, or mentions a name that may; so does a class for its methods. Names are
    compared by spelling, with attributes too, and any mention outside a function body counts, so the answer errs
    towards finding code.
    """
    used = {id(use) for use in uses}
    end = file.end_offset(definition)
    tainted: set[str] = set()
    while True:
        found = {
            name
            for statement in ast.walk(file.tree)
            for name in _names_that_run(statement, used, tainted)
        }
        if found <= tainted:
            break
        tainted |= found
    for statement in file.tree.body:
        if file.start_offset(statement) >= end:
            break
        for node in _run_at_once(statement):
            if file.start_offset(node) < end and (
                id(node) in used or _spelling(node) in tainted
            ):
                return node
        decorated = _tainted_definition_given_to_a_decorator(
            context, file, statement, used, tainted
        )
        if decorated is not None:
            return decorated
    return None


def _spelling(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id if isinstance(node.ctx, ast.Load) else None
    return node.attr if isinstance(node, ast.Attribute) else None


def _mentions(root: ast.AST, used: set[int], tainted: set[str]) -> bool:
    return any(
        id(node) in used or _spelling(node) in tainted for node in ast.walk(root)
    )


def _names_that_run(node: ast.AST, used: set[int], tainted: set[str]) -> Iterator[str]:
    if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef)) and _mentions(
        node, used, tainted
    ):
        yield node.name
    elif (
        isinstance(node, (ast.Assign, ast.AnnAssign, newer_syntax.NamedExpr))
        and node.value is not None
    ):
        lambdas = [
            inner for inner in ast.walk(node.value) if isinstance(inner, ast.Lambda)
        ]
        if any(_mentions(inner, used, tainted) for inner in lambdas):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            yield from (
                name
                for target in targets
                for name in map(_target_name, ast.walk(target))
                if name
            )


def _target_name(node: ast.AST) -> str | None:
    return node.id if isinstance(node, ast.Name) else getattr(node, "attr", None)


def _run_at_once(node: ast.AST) -> Iterator[ast.expr]:
    """The expressions that running the statement may evaluate.

    That leaves out the bodies of functions and of a lambda that is only given a name, but not those of other lambdas,
    which something may call at once.
    """
    if isinstance(node, ast.expr):
        yield node
    for name, value in ast.iter_fields(node):
        if isinstance(node, _FUNCTION_NODES) and name == "body":
            continue
        if (
            isinstance(node, (ast.Assign, ast.AnnAssign))
            and name == "value"
            and isinstance(value, ast.Lambda)
        ):
            value = value.args
        for child in value if isinstance(value, list) else [value]:
            if isinstance(child, ast.AST):
                yield from _run_at_once(child)


def _tainted_definition_given_to_a_decorator(
    context: AnalyzedWorkspace,
    file: SourceFile,
    statement: ast.stmt,
    used: set[int],
    tainted: set[str],
) -> ast.expr | None:
    """A decorator or base class of the workspace gets the function or class, and may call it at once or keep it."""
    for node in ast.walk(statement):
        if not isinstance(node, (*_FUNCTION_NODES, ast.ClassDef)) or not _mentions(
            node, used, tainted
        ):
            continue
        receivers = [*node.decorator_list]
        if isinstance(node, ast.ClassDef):
            receivers += [*node.bases, *(keyword.value for keyword in node.keywords)]
        for receiver in receivers:
            for inner in ast.walk(receiver):
                for occurrence in context.bindings.module_of_file(
                    file.path
                ).occurrences_of_node(inner):
                    if any(
                        o.kind is SymbolKind.BINDING
                        for o in context.bindings.possible_origins_of(occurrence.symbol)
                    ):
                        return receiver
    return None
