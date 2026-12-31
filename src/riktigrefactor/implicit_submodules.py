"""Submodules that importing a standard module loads in another package, where the program may read them as attributes.

`import typing` loads `collections.abc` before Python 3.13, so `collections.abc.Mapping` works in a program that has only
`import collections`, until nothing imports `typing` any more.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor.probe_client import version_that_decides
from riktigrefactor.semantics import Symbol, SymbolKind, analyze_workspace
from riktigrefactor.workspace import SourceFile, Workspace

_COLLECTIONS_ABC = frozenset({"collections.abc"})
_OF_IMPORTLIB = frozenset(
    {
        "importlib._abc",
        "importlib._adapters",
        "importlib._common",
        "importlib.abc",
        "importlib.machinery",
        "importlib.util",
    }
)
_COMPRESSION = frozenset(
    {
        "compression._common",
        "compression._common._streams",
        "compression.zstd",
    }
)
SUBMODULES_LOADED_IN_OTHER_PACKAGES = {
    "dataclasses": _COLLECTIONS_ABC | {"importlib.machinery"},
    "decimal": _COLLECTIONS_ABC,
    "fractions": _COLLECTIONS_ABC,
    "importlib.resources": _COLLECTIONS_ABC
    | _OF_IMPORTLIB
    | _COMPRESSION
    | {"urllib.parse"},
    "pathlib": frozenset({"urllib.parse"}),
    "shutil": _COMPRESSION,
    "statistics": _COLLECTIONS_ABC,
    "subprocess": _COLLECTIONS_ABC,
    "typing": _COLLECTIONS_ABC,
}
"""What each module of STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS loads, in any supported version of Python from 3.7, that importing
the package of the submodule alone does not (derived by a test).
"""

if version_that_decides("submodules") < (3, 7):
    # There `types`, which these import, loads it too.
    SUBMODULES_LOADED_IN_OTHER_PACKAGES.update(
        {
            module: SUBMODULES_LOADED_IN_OTHER_PACKAGES.get(module, frozenset())
            | _COLLECTIONS_ABC
            for module in (
                "argparse",
                "contextlib",
                "copy",
                "enum",
                "functools",
                "importlib",
                "json",
                "pathlib",
                "random",
                "re",
                "shutil",
                "string",
                "textwrap",
                "tokenize",
                "types",
            )
        }
    )


def submodule_that_the_program_may_miss(
    workspace: Workspace, module: str
) -> str | None:
    return next(submodules_that_the_program_may_miss(workspace, module), None)


def submodules_that_the_program_may_miss(
    workspace: Workspace, module: str
) -> Iterator[str]:
    """Each that the program may read as an attribute and have only because something imports `module`."""
    for submodule in sorted(SUBMODULES_LOADED_IN_OTHER_PACKAGES.get(module, ())):
        key = ("reads without importing", submodule)
        if key not in workspace.analysis_cache:
            workspace.analysis_cache[key] = _reads_without_importing(
                workspace, submodule
            )
        if workspace.analysis_cache[key]:
            yield submodule


def _reads_without_importing(workspace: Workspace, submodule: str) -> bool:
    package, _, name = submodule.rpartition(".")
    if not any(package in file.text for file in workspace.files.values()):
        return False
    may_be_any_object = _is_used_as_a_value(workspace, package)
    meanings = analyze_workspace(workspace).meanings
    package_symbol = Symbol(SymbolKind.EXTERNAL, package, (), "")
    for file in workspace.files.values():
        for node, value in _reads_of_attribute(file, name):
            is_the_package = (
                package_symbol in meanings.of_expression(file, value).possible
            )
            if (is_the_package or may_be_any_object) and not _is_imported_before(
                file, submodule, node
            ):
                return True
    return False


def _reads_of_attribute(
    file: SourceFile, name: str
) -> Iterator[tuple[ast.expr, ast.expr]]:
    """Each `value.name`, and each call such as `getattr(value, "name")`, with the value."""
    for node in ast.walk(file.tree):
        if isinstance(node, ast.Attribute) and node.attr == name:
            yield node, node.value
        elif isinstance(node, ast.Call) and len(node.args) > 1:
            if any(
                isinstance(argument, ast.Constant) and argument.value == name
                for argument in node.args[1:]
            ):
                yield node, node.args[0]


def _is_used_as_a_value(workspace: Workspace, package: str) -> bool:
    """The package is given a name other than by an import, or is got by its name, so any object may be it."""
    bindings = analyze_workspace(workspace)
    symbol = Symbol(SymbolKind.EXTERNAL, package, (), "")
    for file in workspace.files.values():
        bases = {
            id(node.value)
            for node in ast.walk(file.tree)
            if isinstance(node, ast.Attribute)
        }
        module = bindings.module_of_file(file.path)
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and node.value == package:
                return True
            if (
                isinstance(node, ast.Name)
                and isinstance(node.ctx, ast.Load)
                and id(node) not in bases
                and any(
                    symbol in bindings.meanings.of_name(occurrence).possible
                    for occurrence in module.occurrences_of_node(node)
                )
            ):
                return True
    return False


def _is_imported_before(file: SourceFile, submodule: str, node: ast.expr) -> bool:
    package, _, name = submodule.rpartition(".")
    for statement in file.tree.body:
        if file.end_offset(statement) > file.start_offset(node):
            return False
        if isinstance(statement, ast.Import):
            names: set[str | None] = {alias.name for alias in statement.names}
        elif isinstance(statement, ast.ImportFrom) and statement.level == 0:
            names = {statement.module}
            if statement.module == package:
                names |= {f"{package}.{alias.name}" for alias in statement.names}
        else:
            continue
        if any(f"{found}.".startswith(f"{submodule}.") for found in names if found):
            return True
    return False
