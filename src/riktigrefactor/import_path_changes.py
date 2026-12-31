"""Code and files that change where imports look for modules, and the other files that a module name may then mean.

After `sys.path.insert(0, "lib")`, `import helper` means `lib/helper.py` when there is one, while the workspace model
resolves it to `helper.py` at the root.
A change is resolved only when its directory is known exactly: `__file__`'s directory joined with literals.
Any other change may put any directory first, so every module name that more than one file may have is ambiguous.
"""

from __future__ import annotations

import ast
import functools
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace, is_call_of_a_builtin
from riktigrefactor.frames_of_python import dotted_path_of
from riktigrefactor.import_roots import DirectoriesOnThePath
from riktigrefactor.module_import_effects import names_the_file_may_be_imported_as
from riktigrefactor.semantics import WorkspaceBindings
from riktigrefactor.source_files import Parts, parts_of
from riktigrefactor.target_python import Target
from riktigrefactor.uses_of_paths import SuspectPaths, Use
from riktigrefactor.workspace import SourceFile, Workspace

LISTS_OF_THE_IMPORT_SYSTEM = {
    "sys.path",
    "sys.meta_path",
    "sys.path_hooks",
    "sys.path_importer_cache",
}
"""What the import system reads to find a module, but `sys.modules`, which other checks follow (derived by a test)."""
FUNCTIONS_OF_SITE_THAT_ONLY_READ = {
    "check_enableusersite",
    "gethistoryfile",
    "getsitepackages",
    "getuserbase",
    "getusersitepackages",
    "makepath",
}
"""Any other function of `site` may add directories to `sys.path`, or run `sitecustomize`, which may."""
_METHODS_THAT_ONLY_READ = {
    "count",
    "index",
    "copy",
    "get",
    "keys",
    "values",
    "items",
    "__contains__",
    "__len__",
    "__iter__",
}
_FUNCTIONS_THAT_ONLY_READ = {
    "len",
    "list",
    "tuple",
    "set",
    "frozenset",
    "sorted",
    "reversed",
    "enumerate",
    "iter",
    "print",
    "repr",
    "str",
    "any",
    "all",
}
_MODULES_OF_PATHS = {"os.path", "posixpath", "ntpath"}


@functools.lru_cache(maxsize=None)
def _what_changes_the_path(target: Target) -> SuspectPaths:
    return SuspectPaths(
        *LISTS_OF_THE_IMPORT_SYSTEM,
        *(
            f"site.{name}"
            for name in target.functions_of_site() - FUNCTIONS_OF_SITE_THAT_ONLY_READ
        ),
    )


@dataclass(frozen=True)
class ImportPathChange:
    description: str
    directory: Parts | None
    """The workspace directory that it puts on the path, when that is known exactly."""


@dataclass(frozen=True)
class OtherFileOfAModule:
    file: SourceFile
    """What the workspace model takes the module name to mean."""
    other: SourceFile
    """What it may mean after the change."""
    change: ImportPathChange


def directories_on_the_path(
    workspace: Workspace, bindings: WorkspaceBindings
) -> DirectoriesOnThePath:
    changes = changes_to_the_import_path(AnalyzedWorkspace(workspace, bindings))
    known = {change.directory for change in changes if change.directory is not None}
    return DirectoriesOnThePath(
        known, any(change.directory is None for change in changes)
    )


def changes_to_the_import_path(context: AnalyzedWorkspace) -> list[ImportPathChange]:
    if "import-path-changes" not in context.cache:
        changes = [
            ImportPathChange(f"{path} may put directories on the import path", None)
            for path in context.workspace.files_changing_the_import_path
        ]
        changes += [
            ImportPathChange(
                f"{path} makes pytest put {'/'.join(directory) or 'the root'} on the import path",
                directory,
            )
            for path, directory in context.workspace.directories_given_to_pytest
        ]
        changes += [
            _change_by(context, use)
            for use in context.bindings.meanings.uses_of(
                _what_changes_the_path(context.workspace.target)
            )
            if use.path not in LISTS_OF_THE_IMPORT_SYSTEM
            or not _only_reads(context, use.file, use.node)
        ]
        context.cache["import-path-changes"] = changes
    return context.cache["import-path-changes"]


def other_files_of_modules(context: AnalyzedWorkspace) -> list[OtherFileOfAModule]:
    """Each file of a module whose name may mean another file of the workspace after a change to the import path."""
    if "other-files-of-modules" not in context.cache:
        found: dict[tuple[str, str], OtherFileOfAModule] = {}
        for change in changes_to_the_import_path(context):
            for other in context.workspace.files.values():
                for name in sorted(_names_after(change, other)):
                    file = context.workspace.modules.get(name)
                    if file is not None and file is not other:
                        found.setdefault(
                            (file.path, other.path),
                            OtherFileOfAModule(file, other, change),
                        )
        context.cache["other-files-of-modules"] = list(found.values())
    return context.cache["other-files-of-modules"]


def _names_after(change: ImportPathChange, file: SourceFile) -> set[str]:
    if change.directory is None:
        return names_the_file_may_be_imported_as(file)
    directory, parts = change.directory, parts_of(file.path)
    if len(parts) > len(directory) and parts[: len(directory)] == directory:
        return {".".join(parts[len(directory) :])}
    return set()


def _change_by(context: AnalyzedWorkspace, use: Use) -> ImportPathChange:
    if use.path not in LISTS_OF_THE_IMPORT_SYSTEM:
        return ImportPathChange(f"{use.file.path} uses {use.description}", None)
    return ImportPathChange(
        f"{use.file.path} changes {use.description}",
        _directory_put_on_the_path(context, use.file, use.node),
    )


def _only_reads(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr | ast.alias
) -> bool:
    parent = context.parents.of(file, node)
    if isinstance(parent, ast.Subscript):
        return parent.value is node and isinstance(parent.ctx, ast.Load)
    if isinstance(parent, (ast.Compare, ast.Expr)):
        return True
    if isinstance(parent, (ast.For, ast.comprehension)):
        return parent.iter is node
    if isinstance(parent, ast.Attribute):
        return parent.attr in _METHODS_THAT_ONLY_READ
    return (
        isinstance(parent, ast.Call)
        and is_call_of_a_builtin(context, file, parent, _FUNCTIONS_THAT_ONLY_READ)
        and node in parent.args
    )


def _directory_put_on_the_path(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr | ast.alias
) -> Parts | None:
    """The directory of `sys.path.insert(i, d)` or `sys.path.append(d)`, when it is known exactly."""
    method = context.parents.of(file, node)
    call = (
        context.parents.of(file, method) if isinstance(method, ast.Attribute) else None
    )
    if not (
        isinstance(call, ast.Call)
        and call.func is method
        and not call.keywords
        and dotted_path_of(context, file, node) == "sys.path"
    ):
        return None
    if (method.attr, len(call.args)) not in (("insert", 2), ("append", 1)):
        return None
    return _workspace_path_of(context, file, call.args[-1])


def _workspace_path_of(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr
) -> Parts | None:
    """The path, relative to the workspace root, of what an expression of `__file__` and `os.path` names."""
    if isinstance(node, ast.Name) and node.id == "__file__":
        rebinds = any(
            isinstance(n, ast.Name)
            and n.id == "__file__"
            and not isinstance(n.ctx, ast.Load)
            for n in ast.walk(file.tree)
        )
        return None if rebinds else tuple(file.path.split("/"))
    if not isinstance(node, ast.Call) or node.keywords or not node.args:
        return None
    module, _, function = (dotted_path_of(context, file, node.func) or "").rpartition(
        "."
    )
    if module not in _MODULES_OF_PATHS:
        return None
    path = _workspace_path_of(context, file, node.args[0])
    if path is None:
        return None
    if function in ("abspath", "normpath", "realpath") and len(node.args) == 1:
        return path
    if function == "dirname" and len(node.args) == 1:
        return path[:-1] if path else None
    if function == "join":
        parts = list(path)
        for argument in node.args[1:]:
            if not (
                isinstance(argument, ast.Constant) and isinstance(argument.value, str)
            ):
                return None
            text = argument.value.replace("\\", "/")
            if text.startswith("/") or ":" in text:
                return None
            for part in text.split("/"):
                if part == "..":
                    if not parts:
                        return None
                    parts.pop()
                elif part not in ("", "."):
                    parts.append(part)
        return tuple(parts)
    return None
