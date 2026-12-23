"""Imports whose module name means another file of the workspace when a script runs from its own directory.

`python app/main.py` puts `app` first on `sys.path`, so `import util` there, and in what it imports, means `app/util.py`,
while the workspace model resolves it to `util.py` at the root.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.import_path_changes import other_files_of_modules
from riktigrefactor.module_import_effects import (
    ImportStatement,
    names_the_file_may_be_imported_as,
)
from riktigrefactor.semantics import Occurrence, SymbolKind
from riktigrefactor.source_files import Parts, imports_of, parts_of, without_suffix
from riktigrefactor.workspace import SourceFile


@dataclass(frozen=True)
class AmbiguousImport:
    importer: SourceFile
    statement: ImportStatement
    file: SourceFile
    """What the workspace model takes the import to mean."""
    other: SourceFile
    """What it may mean instead."""
    when: str = "when a script next to that file runs"


def ambiguous_imports(context: AnalyzedWorkspace) -> list[AmbiguousImport]:
    if "ambiguous-imports" not in context.cache:
        context.cache["ambiguous-imports"] = list(_find_ambiguous_imports(context))
    return context.cache["ambiguous-imports"]


def file_that_a_new_import_may_mean(
    context: AnalyzedWorkspace, importer: SourceFile, file: SourceFile
) -> tuple[SourceFile, str] | None:
    """Another file that `importer` may get when it imports `file` by its module name, and when."""
    for other, directory in _other_files_with_the_name(context, file):
        if importer.path in _files_run_from(context, directory):
            return other, "when a script next to that file runs"
    for found in other_files_of_modules(context):
        if found.file is file:
            return found.other, f"when {found.change.description}"
    return None


def files_led_through(
    context: AnalyzedWorkspace, occurrences: Iterable[Occurrence]
) -> set[str]:
    """The paths of the files that the names of the occurrences go through: those that bind them, and `m` in `m.name`."""
    bindings = context.bindings
    modules: set[str] = set()
    for occurrence in occurrences:
        modules |= {
            symbol.module
            for symbol in bindings.alias_chain(occurrence.symbol)
            if symbol.is_module_global
        }
        node = occurrence.node
        while isinstance(node, ast.Attribute):
            node = node.value
            for base in bindings.module_of_file(occurrence.file).occurrences_of_node(
                node
            ):
                modules |= {
                    s.module
                    for s in bindings.alias_chain(base.symbol)
                    if s.kind is SymbolKind.MODULE or s.is_module_global
                }
    return {
        bindings.modules[module].file.path
        for module in modules
        if module in bindings.modules
    }


def _find_ambiguous_imports(context: AnalyzedWorkspace) -> Iterator[AmbiguousImport]:
    for file in context.workspace.files.values():
        for other, directory in _other_files_with_the_name(context, file):
            for path in sorted(_files_run_from(context, directory)):
                importer = context.file(path)
                for statement in ast.walk(importer.tree):
                    if isinstance(
                        statement, (ast.Import, ast.ImportFrom)
                    ) and _may_lead_to(statement, file.module_name):
                        yield AmbiguousImport(importer, statement, file, other)
    for found in other_files_of_modules(context):
        for importer in context.workspace.files.values():
            for statement in ast.walk(importer.tree):
                if isinstance(statement, (ast.Import, ast.ImportFrom)) and _may_lead_to(
                    statement, found.file.module_name
                ):
                    yield AmbiguousImport(
                        importer,
                        statement,
                        found.file,
                        found.other,
                        f"when {found.change.description}",
                    )


def _other_files_with_the_name(
    context: AnalyzedWorkspace, file: SourceFile
) -> Iterator[tuple[SourceFile, Parts]]:
    """Each other file with the same module name below some directory, and that directory."""
    if file.module_name is None:
        return
    length = file.module_name.count(".") + 1
    for other in context.workspace.files.values():
        if other is not file and file.module_name in names_the_file_may_be_imported_as(
            other
        ):
            yield other, parts_of(other.path)[:-length]


def _may_lead_to(statement: ImportStatement, module: str) -> bool:
    if isinstance(statement, ast.Import):
        return any(
            f"{module}.".startswith(f"{a.name}.") or a.name.startswith(f"{module}.")
            for a in statement.names
        )
    return statement.level == 0 and any(
        module in (statement.module, f"{statement.module}.{alias.name}")
        for alias in statement.names
    )


def _files_run_from(context: AnalyzedWorkspace, directory: Parts) -> set[str]:
    """The paths of the files that run when a script of the directory runs."""
    files = context.workspace.files
    imports = {path: imports_of(path, file.tree) for path, file in files.items()}
    absolute = {name for found in imports.values() for name in found.absolute}
    relative = {place for found in imports.values() for place in found.relative}

    def may_be_a_script(file: SourceFile) -> bool:
        is_imported = parts_of(file.path) in relative or not absolute.isdisjoint(
            names_the_file_may_be_imported_as(file)
        )
        is_named_main = without_suffix(file.path).rpartition("/")[2] in (
            "main",
            "__main__",
        )
        return (
            not is_imported
            or is_named_main
            or any(_is_main_guard(node) for node in file.tree.body)
        )

    pending = [
        f
        for f in files.values()
        if tuple(f.path.split("/"))[:-1] == directory and may_be_a_script(f)
    ]
    reached = {file.path for file in pending}
    while pending:
        found = imports[pending.pop().path]
        for file in files.values():
            if file.path not in reached and (
                parts_of(file.path) in found.relative
                or not found.absolute.isdisjoint(
                    names_the_file_may_be_imported_as(file)
                )
            ):
                reached.add(file.path)
                pending.append(file)
    return reached


def _is_main_guard(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.If) and any(
        isinstance(n, ast.Name) and n.id == "__name__" for n in ast.walk(statement.test)
    )
