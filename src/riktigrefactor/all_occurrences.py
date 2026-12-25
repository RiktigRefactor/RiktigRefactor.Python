"""Finds every occurrence of an expression for a request with `allOccurrences`, which replaces all of them or refuses.

The caller may then change the expression in the one place where it is left, so an occurrence that stays behind must
never go unnoticed: whatever may be one is one, and the refactoring refuses when it cannot replace it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from riktigrefactor import newer_syntax
from riktigrefactor.protocol import Location, Reason, RefusalError
from riktigrefactor.semantics import ModuleBindings, Symbol
from riktigrefactor.syntax_trees import is_same_code
from riktigrefactor.workspace import SourceFile

_STRINGS_WITH_FIELDS = tuple(
    getattr(ast, name) for name in ("JoinedStr", "TemplateStr") if hasattr(ast, name)
)


@dataclass(frozen=True)
class OccurrencesInScope:
    values: tuple[ast.expr, ...]
    """In the order of the file, with the selected expression."""
    singleton_patterns: tuple[ast.AST, ...]
    """`None`, `True`, or `False` as a pattern, as in `case None:`, when the selection is that literal."""
    augmented_targets: tuple[ast.expr, ...]
    """As in `a.b += 1`, which reads `a.b`, and has no place for anything else that gives its value."""


def occurrences_in_scope(
    file: SourceFile,
    bindings: ModuleBindings | None,
    scope: Sequence[ast.AST],
    selected: ast.expr,
) -> OccurrencesInScope:
    """What is written like the selection in the scope, and can mean the same. A literal needs no bindings."""

    def is_occurrence(node: ast.AST) -> bool:
        return is_same_code(node, selected, ignoring_context=True) and (
            bindings is None or may_mean_the_same(file, bindings, selected, node)
        )

    values = []
    patterns = []
    augmented = []
    for node in _nodes_with_code(scope):
        if isinstance(node, ast.AugAssign):
            if is_occurrence(node.target):
                augmented.append(node.target)
        elif isinstance(node, newer_syntax.MatchSingleton):
            if (
                isinstance(selected, ast.Constant)
                and selected.value is node.value
                and selected.value is not Ellipsis
            ):
                patterns.append(node)
        elif (
            isinstance(node, ast.expr)
            and isinstance(getattr(node, "ctx", ast.Load()), ast.Load)
            and is_occurrence(node)
        ):
            values.append(node)
    values.sort(key=file.start_offset)
    return OccurrencesInScope(tuple(values), tuple(patterns), tuple(augmented))


def _nodes_with_code(scope: Sequence[ast.AST]) -> Iterator[ast.AST]:
    """The literal text of an f-string is a constant in the syntax tree, but no expression, so it is left out."""
    to_visit = list(scope)
    while to_visit:
        node = to_visit.pop()
        yield node
        children = ast.iter_child_nodes(node)
        if isinstance(node, _STRINGS_WITH_FIELDS):
            children = (
                child for child in children if not isinstance(child, ast.Constant)
            )
        to_visit.extend(children)


def may_mean_the_same(
    file: SourceFile, bindings: ModuleBindings, selected: ast.AST, other: ast.AST
) -> bool:
    """Whether each name in the one can be what it is in the other, which is written the same.

    A name that belongs to a scope in the expression, such as a parameter of a lambda, does in the other too.
    """
    names = [node for node in ast.walk(selected) if isinstance(node, ast.Name)]
    other_names = [node for node in ast.walk(other) if isinstance(node, ast.Name)]
    start, end = file.start_offset(selected), file.end_offset(selected)
    for name, other_name in zip(names, other_names):
        symbols = _possible_symbols(bindings, name)
        if any(start <= key.start_offset < end for s in symbols for key in s.scope):
            continue
        if symbols.isdisjoint(_possible_symbols(bindings, other_name)):
            return False
    return True


def _possible_symbols(bindings: ModuleBindings, name: ast.Name) -> set[Symbol]:
    return {
        symbol
        for occurrence in bindings.occurrences_of_node(name)
        for symbol in (occurrence.symbol, *occurrence.alternatives)
    }


def reasons_against_what_is_no_value(
    file: SourceFile, code: str, found: OccurrencesInScope
) -> list[Reason]:
    return [
        *(
            Reason(
                code,
                "This pattern is the same literal, and only a literal can stand there.",
                file.location_of_node(pattern),
            )
            for pattern in found.singleton_patterns
        ),
        *(
            Reason(
                code,
                "This augmented assignment reads the expression and assigns to it, so nothing can take its place.",
                file.location_of_node(target),
            )
            for target in found.augmented_targets
        ),
    ]


def reasons_against(check, occurrences: Sequence[ast.expr]) -> dict[int, Reason]:
    """The refusal of `check(occurrence)` for each occurrence that has one, by the `id` of the occurrence."""
    reasons = {}
    for occurrence in occurrences:
        try:
            check(occurrence)
        except RefusalError as refusal:
            reasons[id(occurrence)] = refusal.to_reason()
    return reasons


def in_order_of_the_file(reasons: Sequence[Reason]) -> list[Reason]:
    """Those without a location come last."""
    with_location = [reason for reason in reasons if reason.location is not None]
    without = [reason for reason in reasons if reason.location is None]
    return [*sorted(with_location, key=lambda r: r.location.start), *without]


def advice_to_give_some(
    also: Sequence[Location], other_selection: Location | None = None
) -> str:
    """`other_selection` is the location to select instead of the one that the request gives."""
    flags = " ".join(f"--also {range_text(location)}" for location in also)
    if other_selection is not None:
        flags = f"--range {range_text(other_selection)} {flags}"
    return (
        f"To replace only some occurrences, give `{flags}` (`additionalOccurrences`) instead of `--all` "
        "(`allOccurrences`); the others then stay as they are."
    )


def range_text(location: Location) -> str:
    start, end = location.start, location.end
    return f"{start.line}:{start.column}-{end.line}:{end.column}"
