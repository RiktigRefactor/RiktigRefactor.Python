"""Cross-checks our scope analysis against CPython's own `symtable` (a safety net, not the source of truth).

For every function, lambda, and class scope that we can pair with a `symtable` table, each name we classified
as local, global, or free must be classified the same way by `symtable`.
Comprehension scopes are not compared: since Python 3.12 they are inlined into their parent's table.
"""

from __future__ import annotations

from dataclasses import dataclass

from riktigrefactor.protocol import SemanticModelError
from riktigrefactor.strict_zip import zip_strict
from riktigrefactor.target_python import CompiledScope, DoesNotCompileError, Target

_COMPREHENSION_TABLE_NAMES = {"listcomp", "setcomp", "dictcomp", "genexp"}
_INTERNAL_NAME_PREFIXES = (".",)
_IMPLICIT_NAMES = {
    "__class__",
    "__classdict__",
    "__module__",
    "__qualname__",
    "__firstlineno__",
    "__static_attributes__",
    "__type_params__",
    "__annotations__",
    "__annotate__",
    "__conditional_annotations__",
}


@dataclass(frozen=True)
class ScopeSummary:
    """What our analysis decided for one scope; `classifications` maps a name to "local", "global", or "free"."""

    symtable_type: str
    name: str
    line: int
    classifications: dict[str, str]


def _flatten(table: CompiledScope) -> list[CompiledScope]:
    flattened = []
    for child in table.children:
        flattened.append(child)
        flattened.extend(_flatten(child))
    return flattened


def check_against_symtable(
    target: Target, path: str, text: str, summaries: list[ScopeSummary]
) -> None:
    try:
        root = target.module_scope(path, text)
    except DoesNotCompileError as error:
        raise SemanticModelError(
            f"{path}: the symbol table cannot be built: {error}"
        ) from error
    tables_by_key: dict[tuple[str, str, int], list[CompiledScope]] = {}
    for table in _flatten(root):
        if table.kind not in ("function", "class"):
            continue
        name = table.name
        if table.kind == "function" and name in _COMPREHENSION_TABLE_NAMES:
            continue
        if name == "lambda":
            name = "<lambda>"
        tables_by_key.setdefault((table.kind, name, table.line), []).append(table)
    summaries_by_key: dict[tuple[str, str, int], list[ScopeSummary]] = {}
    for summary in summaries:
        summaries_by_key.setdefault(
            (summary.symtable_type, summary.name, summary.line), []
        ).append(summary)
    for key, group in summaries_by_key.items():
        tables = tables_by_key.get(key, [])
        if len(tables) != len(group):
            continue
        for summary, table in zip_strict(group, tables):
            _compare(path, summary, table)


def _compare(path: str, summary: ScopeSummary, table: CompiledScope) -> None:
    for name, ours in summary.classifications.items():
        if name in _IMPLICIT_NAMES or name.startswith(_INTERNAL_NAME_PREFIXES):
            continue
        if name not in table.names:
            continue
        how = table.names[name]
        theirs = "global" if how in ("declared global", "implicit global") else how
        if ours != theirs:
            raise SemanticModelError(
                f"{path}: line {summary.line}: we classify {name} in {summary.name} as {ours}, "
                f"but Python's symbol table says {theirs}."
            )
