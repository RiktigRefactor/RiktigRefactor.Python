"""Checks that code which a refactoring wrapped or moved is the same code with the same bindings.

`verify_edits` does not compare the text that such a refactoring replaces. This compares it node by node, in order: the
moved code's syntax tree must equal the original's, each of its names must bind to what the original's bound to, after
the mapping that the refactoring intends (such as local -> parameter), and every other name in the new text must be one
that the refactoring says it generated. A failure is a bug in the refactoring (`internal-verification-failed`).
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from typing import Callable

from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
)
from riktigrefactor.strict_zip import zip_strict

_KINDS_OF_NAMES_IN_AN_UNKNOWN_OBJECT = {
    SymbolKind.ATTRIBUTE,
    SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE,
}
SymbolCheck = Callable[[Symbol, Symbol], bool]
"""Whether the symbol of the original, then of the moved code, are the same one after the intended mapping."""


def moved_code_changed(message: str) -> RefusalError:
    return RefusalError(
        RefusalCodes.INTERNAL_VERIFICATION_FAILED,
        f"The moved code is not the original code: {message}",
    )


def _same_constant(old: object, new: object) -> bool:
    return type(old) is type(new) and repr(old) == repr(
        new
    )  # repr tells -0.0 from 0.0, and nan equals itself


def nodes_in_order(old: ast.AST, new: ast.AST) -> Iterator[tuple[ast.AST, ast.AST]]:
    """Each node of the original with its counterpart; raises at the first difference."""
    if type(old) is not type(new):
        raise moved_code_changed(f"{type(old).__name__} became {type(new).__name__}.")
    yield old, new
    for name in old._fields:
        old_value, new_value = getattr(old, name, None), getattr(new, name, None)
        old_items = old_value if isinstance(old_value, list) else [old_value]
        new_items = new_value if isinstance(new_value, list) else [new_value]
        if len(old_items) != len(new_items):
            raise moved_code_changed(f"{type(old).__name__}.{name} has another length.")
        for old_item, new_item in zip_strict(old_items, new_items):
            if isinstance(old_item, ast.AST) and isinstance(new_item, ast.AST):
                yield from nodes_in_order(old_item, new_item)
            elif (
                isinstance(old_item, ast.AST)
                or isinstance(new_item, ast.AST)
                or not _same_constant(old_item, new_item)
            ):
                raise moved_code_changed(f"{type(old).__name__}.{name} differs.")


class MovedCodeCheck:
    def __init__(
        self,
        before: WorkspaceBindings,
        after: WorkspaceBindings,
        old_path: str,
        new_path: str,
        is_same_symbol: SymbolCheck,
    ) -> None:
        self.old_module = before.module_of_file(old_path)
        self.new_module = after.module_of_file(new_path)
        self.is_same_symbol = is_same_symbol
        self.new_symbol_of: dict[Symbol, Symbol] = {}
        self.old_symbol_of: dict[Symbol, Symbol] = {}
        self.accounted_for: set[int] = set()
        """The ids of the new occurrences that were compared or that the refactoring generated."""

    def compare(self, old_root: ast.AST, new_root: ast.AST) -> None:
        for old_node, new_node in nodes_in_order(old_root, new_root):
            self.compare_names(old_node, new_node)

    def compare_names(self, old_node: ast.AST, new_node: ast.AST) -> None:
        old_occurrences = self.old_module.occurrences_of_node(old_node)
        new_occurrences = self.new_module.occurrences_of_node(new_node)
        if len(old_occurrences) != len(new_occurrences):
            raise moved_code_changed(
                f"a {type(old_node).__name__} names something else."
            )
        for old, new in zip_strict(old_occurrences, new_occurrences):
            self._compare_occurrence(old, new)
            self.accounted_for.add(id(new))

    def _compare_occurrence(self, old: Occurrence, new: Occurrence) -> None:
        if old.role is not new.role or old.source_name != new.source_name:
            raise moved_code_changed(
                f"{old.source_name} ({old.role.value}) became {new.source_name} ({new.role.value})."
            )
        if (
            old.symbol.kind not in _KINDS_OF_NAMES_IN_AN_UNKNOWN_OBJECT
            and new.symbol.kind in _KINDS_OF_NAMES_IN_AN_UNKNOWN_OBJECT
            and new.symbol.name == new.source_name  # so it is not a private name
            and not new.alternatives
        ):
            # A function or package became a parameter, so what it is is not known any more. Its own name is compared
            # too, so it is the same object, in which the same name is looked up.
            return
        old_symbols = [old.symbol, *old.alternatives]
        new_symbols = [new.symbol, *new.alternatives]
        if new.symbol.scope and not new.alternatives:
            # A variable read in a class body can also be a global; a parameter that replaces it cannot.
            old_symbols = old_symbols[:1]
        if len(old_symbols) != len(new_symbols):
            raise moved_code_changed(f"{old.source_name} can refer to other things.")
        for old_symbol, new_symbol in zip_strict(old_symbols, new_symbols):
            one_to_one = (
                self.new_symbol_of.setdefault(old_symbol, new_symbol) == new_symbol
                and self.old_symbol_of.setdefault(new_symbol, old_symbol) == old_symbol
            )
            if not one_to_one or not self.is_same_symbol(old_symbol, new_symbol):
                raise moved_code_changed(f"{old.source_name} refers to something else.")

    def accept_generated(
        self, node: ast.AST, role: OccurrenceRole, symbol: Symbol
    ) -> None:
        """The refactoring wrote this name itself, and means it to be the symbol."""
        occurrences = self.new_module.occurrences_of_node(node)
        if len(occurrences) != 1:
            raise moved_code_changed(
                f"a generated {type(node).__name__} is not one name."
            )
        [occurrence] = occurrences
        if occurrence.role is not role or occurrence.symbol != symbol:
            raise moved_code_changed(
                f"the generated name {occurrence.source_name} refers to something else."
            )
        self.accounted_for.add(id(occurrence))

    def check_every_name_is_accounted_for(
        self, regions: Sequence[tuple[int, int]]
    ) -> None:
        for occurrence in self.new_module.occurrences:
            in_region = any(
                start <= occurrence.start_offset < end for start, end in regions
            )
            if in_region and id(occurrence) not in self.accounted_for:
                raise moved_code_changed(
                    f"nothing accounts for the name {occurrence.source_name}."
                )
