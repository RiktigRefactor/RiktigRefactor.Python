"""Which modules an import statement names, and which files of the workspace running a file imports."""

from __future__ import annotations

import ast

from riktigrefactor.semantics import analyze_workspace
from riktigrefactor.workspace import SourceFile, Workspace


def files_imported_by(workspace: Workspace, file: SourceFile) -> set[str]:
    """The paths of the workspace files that running the file imports, directly or through other imports."""
    meanings = analyze_workspace(workspace).meanings
    reached: set[str] = set()
    pending = [file]
    while pending:
        current = pending.pop()
        for node in ast.walk(current.tree):
            for module in modules_named_by(current, node):
                parts = module.split(".")
                for length in range(1, len(parts) + 1):
                    name = ".".join(parts[:length])
                    for key in (
                        name,
                        *meanings.roots.other_modules(current, name, False),
                    ):
                        imported = meanings.file_of_module(key)
                        if imported is not None and imported.path not in reached:
                            reached.add(imported.path)
                            pending.append(imported)
    return reached


def modules_named_by(file: SourceFile, node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if not isinstance(node, ast.ImportFrom):
        return []
    module = node.module or ""
    if node.level:
        base = file.containing_package_name
        for _ in range(node.level - 1):
            base = base.rpartition(".")[0]
        module = ".".join(part for part in (base, node.module) if part)
    return [module, *(f"{module}.{alias.name}" for alias in node.names)]
