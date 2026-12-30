"""`typing.TYPE_CHECKING`, which is false while the program runs, so that code under `if TYPE_CHECKING:` never runs."""

from __future__ import annotations

import ast

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.module_import_effects import type_checking_may_be_set
from riktigrefactor.semantics import SymbolKind
from riktigrefactor.workspace import SourceFile


def is_type_checking(
    context: AnalyzedWorkspace, file: SourceFile, test: ast.expr
) -> bool:
    """`TYPE_CHECKING` or `typing.TYPE_CHECKING`, from the `typing` module, when nothing can set it to true."""
    if type_checking_may_be_set(context.workspace):
        return False
    module = context.bindings.module_of_file(file.path)
    if isinstance(test, ast.Name):
        origins = [
            context.bindings.origin_of(occurrence.symbol)
            for occurrence in module.occurrences_of_node(test)
        ]
        return bool(origins) and all(
            origin.kind is SymbolKind.EXTERNAL
            and origin.module == "typing"
            and origin.name == "TYPE_CHECKING"
            for origin in origins
        )
    if (
        isinstance(test, ast.Attribute)
        and test.attr == "TYPE_CHECKING"
        and isinstance(test.value, ast.Name)
    ):
        origins = [
            context.bindings.origin_of(occurrence.symbol)
            for occurrence in module.occurrences_of_node(test.value)
        ]
        return bool(origins) and all(
            origin.kind is SymbolKind.EXTERNAL
            and origin.module == "typing"
            and origin.name == ""
            for origin in origins
        )
    return False
