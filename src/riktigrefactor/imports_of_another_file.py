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
from riktigrefactor.import_roots import (
    files_run_from,
    imports_of_files,
    may_be_a_script,
)
from riktigrefactor.module_import_effects import (
    ImportStatement,
    names_the_file_may_be_imported_as,
)
from riktigrefactor.protocol import RefusalCodes, RefusalError
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    Symbol,
    SymbolKind,
)
from riktigrefactor.source_files import (
    Parts,
    imports_of,
    parts_of,
    with_parents,
)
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
        if importer.path in files_run_from(context.workspace, directory):
            return other, "when a script next to that file runs"
    for found in other_files_of_modules(context):
        if found.file is file:
            return found.other, f"when {found.change.description}"
    return None


def why_a_new_import_may_fail(
    context: AnalyzedWorkspace,
    importer: SourceFile,
    target: SourceFile,
    has_such_an_import: bool = False,
) -> str | None:
    """Why `from target import name`, by the module name of `target`, may not work in the file, or not mean `target`.

    Some import must show that the directory we take for the import root is one; relative imports do not show it. A
    script has its own directory as the import root, so there an import of its own package fails.
    """
    name = target.module_name
    found = file_that_a_new_import_may_mean(context, importer, target)
    if found is not None:
        other, when = found
        return f"{importer.path} would import {name}, which means {other.path} {when}."
    why = why_a_new_import_in_the_file_may_fail(context, importer)
    if why is not None:
        return f"{importer.path} would import {name}, which may fail: {why}."
    is_in_the_same_directory = (
        parts_of(importer.path)[:-1] == parts_of(target.path)[:-1]
    )
    if has_such_an_import or ("." not in (name or "") and is_in_the_same_directory):
        return None
    if not is_shown_to_be_importable(context, target):
        return (
            f"{importer.path} would import {name}, but no file shows that {target.path} can be imported by that name; "
            "its import root may be another directory."
        )
    if _may_run_from_its_own_directory(context, importer):
        return (
            f"{importer.path} would import {name}, but {importer.path} may run as a script, whose import root is its "
            "own directory."
        )
    return None


def why_a_new_import_in_the_file_may_fail(
    context: AnalyzedWorkspace, file: SourceFile
) -> str | None:
    """A file, or its package, that is imported by a short name may run where the names of the workspace do not work."""
    if file.module_name is None:
        return None
    short_names = names_the_file_may_be_imported_as(file) - {file.module_name}
    for name in with_parents(file.module_name):
        parts = name.split(".")
        short_names |= {".".join(parts[start:]) for start in range(1, len(parts))}
    for importer, imports in imports_of_files(context.workspace).items():
        for name in sorted(short_names & imports.absolute):
            return f"{importer} imports {name}, which may be a short name of {file.path} or its package"
    return None


def is_shown_to_be_importable(context: AnalyzedWorkspace, target: SourceFile) -> bool:
    def root_and_package(file: SourceFile) -> tuple[Parts, str]:
        name = file.module_name or ""
        length = len(parts_of(file.path)) - name.count(".") - 1
        package = name.partition(".")[0] if "." in name else ""
        return parts_of(file.path)[:length], package

    root, package = root_and_package(target)
    for file in context.workspace.files.values():
        for name in imports_of(file.path, file.tree).absolute:
            imported = context.workspace.modules.get(name)
            if imported is None:
                continue
            imported_root, imported_package = root_and_package(imported)
            if imported_root == root and package in (
                "",
                imported_package,
                imported.module_name,
            ):
                return True
    return False


def _may_run_from_its_own_directory(
    context: AnalyzedWorkspace, file: SourceFile
) -> bool:
    """A file of a package that may be a script, and does not import anything that shows its package importable."""
    if file.module_name is None or "." not in file.module_name:
        return False
    roots = context.bindings.meanings.roots
    top = file.module_name.partition(".")[0]
    names = [
        name
        for statement in file.tree.body
        if isinstance(statement, (ast.Import, ast.ImportFrom))
        for name in imports_of(
            file.path, ast.Module(body=[statement], type_ignores=[])
        ).absolute
    ]
    if any(name.partition(".")[0] == top for name in names):
        return False
    place = parts_of(file.path)[:-1]
    if any(
        context.bindings.meanings.file_of_module(key) is not None
        and parts_of(context.bindings.meanings.file_of_module(key).path)[:-1] == place
        for name in names
        for key in roots.other_modules(file, name, False)
    ):
        return True
    return may_be_a_script(context.workspace, file)


def check_no_import_only_may_mean(context: AnalyzedWorkspace, symbol: Symbol) -> None:
    """Refuses a global that code reaches through an import that means its file only from some import roots, as in a
    script that imports the file next to it by its bare name: the tool cannot change such an import, nor trust it.
    """
    bindings = context.bindings
    for occurrence in bindings.occurrences:
        if occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME:
            may_mean = bool(occurrence.alternatives) and bindings.may_use(
                occurrence, symbol
            )
        else:
            may_mean = (
                occurrence.symbol.kind is SymbolKind.ATTRIBUTE
                and symbol in occurrence.alternatives
            )
        if may_mean:
            file = context.file(occurrence.file)
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"{occurrence.source_name} in {file.path} may or may not be {symbol.name} of "
                f"{bindings.modules[symbol.module].file.path}: that depends on the directory that Python imports from.",
                file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )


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
            for path in sorted(files_run_from(context.workspace, directory)):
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


def _may_lead_to(statement: ImportStatement, module: str | None) -> bool:
    if isinstance(statement, ast.Import):
        return any(
            f"{module}.".startswith(f"{a.name}.") or a.name.startswith(f"{module}.")
            for a in statement.names
        )
    return statement.level == 0 and any(
        module in (statement.module, f"{statement.module}.{alias.name}")
        for alias in statement.names
    )
