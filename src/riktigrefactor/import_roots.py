"""Which files of the workspace an import can mean, besides the one that its module name means from the root.

`python app/main.py` puts `app` first on `sys.path`, so `import util` there, and in what it imports, means `app/util.py`,
also when the root has a `util.py`. `sys.path.insert(0, ...)`, PYTHONPATH, and a test runner do the same for other
directories. name_meanings.py asks this module about every import, so all that follows a name sees each file it can mean.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from riktigrefactor.source_files import (
    ImportsOfFile,
    Parts,
    imports_of,
    names_the_path_may_be_imported_as,
    parts_of,
    without_suffix,
)
from riktigrefactor.spelled_names import words_of_code_in
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.standard_modules import MODULES_FOUND_BEFORE_ANY_FILE
from riktigrefactor.workspace import SourceFile, Workspace

NO_MODULES: frozenset[str] = frozenset()


def is_key_without_a_module_name(module: str) -> bool:
    """A key such as `<file:my-app/util.py>`, for a place that has no dotted name from the root."""
    return module.startswith("<")


class DirectoriesOnThePath:
    """What the workspace shows about the directories that code and files put on the import path."""

    def __init__(self, known: Iterable[Parts], others_may_be_added: bool) -> None:
        self.known = frozenset(known)
        self.others_may_be_added = others_may_be_added


class ImportRoots:
    def __init__(
        self, workspace: Workspace, directories: DirectoriesOnThePath | None = None
    ) -> None:
        self.workspace = workspace
        self.directories = directories or DirectoriesOnThePath((), False)
        self.asks_which_file_comes_first = False
        """Whether an import could mean two files, or a file and a module of Python, which `directories` decides."""
        self._keys: dict[Parts, str] = {}
        self._places: dict[str, Parts] = {}
        self._by_name: dict[str, list[tuple[str, Parts]]] = {}
        self._known_names: set[str] = set()
        self._cache: dict[tuple[str, str], frozenset[str]] = {}
        self._find_places()

    def _find_places(self) -> None:
        for file in self.workspace.files.values():
            for path in (file.path, *file.paths_through_links):
                self._keys[parts_of(path)] = file.module_key
            self._places[file.module_key] = parts_of(file.path)
        for file in self.workspace.files.values():
            parts = parts_of(file.path)
            names = (file.module_name or "").split(".")
            for length in range(1, len(parts)):
                directory = parts[:length]
                if directory in self._keys:
                    continue
                name = ".".join(names[: length - len(parts)])
                key = name or f"<directory:{'/'.join(directory)}>"
                self._keys[directory] = key
                self._places.setdefault(key, directory)
        self._known_names = {
            key for key in self._places if not is_key_without_a_module_name(key)
        }
        for parts, key in self._keys.items():
            for start in range(len(parts) - 1, -1, -1):
                if not parts[start].isidentifier():
                    break
                self._by_name.setdefault(".".join(parts[start:]), []).append(
                    (key, parts[:start])
                )

    def submodule(self, module: str, name: str) -> str | None:
        """The key of the module that `module.name` can be, when `module` is a key of this workspace."""
        place = self._places.get(module)
        return None if place is None else self._keys.get((*place, name))

    def other_modules(
        self, importer: SourceFile, module: str, is_relative: bool
    ) -> frozenset[str]:
        """The keys of the modules that an import of `module` in the file can mean, besides that module name.

        For a name that means nothing from the root, that is every module with the name below any directory. Where the
        name already means a file or a module of Python, something in the workspace must put the other one first.
        """
        if is_relative:
            return self._module_beside(importer, module)
        cached = self._cache.get((importer.path, module))
        if cached is None:
            cached = frozenset(self._find_other_modules(importer, module))
            self._cache[importer.path, module] = cached
        return cached

    def _module_beside(self, importer: SourceFile, module: str) -> frozenset[str]:
        """A relative import in a file without a module name, which the walker of names leaves as `..lib`."""
        rest = module.lstrip(".")
        level = len(module) - len(rest)
        directory = tuple(importer.path.split("/"))[:-1]
        if level == 0 or level - 1 > len(directory):
            return NO_MODULES
        place = directory[: len(directory) - level + 1]
        key = self._keys.get((*place, *(rest.split(".") if rest else ())))
        return NO_MODULES if key is None else frozenset({key})

    def _find_other_modules(self, importer: SourceFile, module: str) -> Iterable[str]:
        top = module.partition(".")[0]
        if top in MODULES_FOUND_BEFORE_ANY_FILE:
            return
        is_of_python = top in STANDARD_LIBRARY_MODULES
        for key, root in self._by_name.get(module, []):
            if key == module:
                continue
            if is_of_python or module in self._known_names:
                self.asks_which_file_comes_first = True
                if not self._comes_first(root, importer, is_of_python):
                    continue
            yield key

    def _comes_first(
        self, root: Parts, importer: SourceFile, is_of_python: bool
    ) -> bool:
        if root in self.directories.known:
            return True
        if self.directories.others_may_be_added and not is_of_python:
            return True
        return importer.path in files_run_from(self.workspace, root)


def files_run_from(workspace: Workspace, directory: Parts) -> frozenset[str]:
    """The paths of the files that run when a script of the directory runs."""
    cached = workspace.analysis_cache.setdefault("files run from", {})
    if directory not in cached:
        cached[directory] = frozenset(_find_files_run_from(workspace, directory))
    return cached[directory]


def _find_files_run_from(workspace: Workspace, directory: Parts) -> set[str]:
    files = workspace.files
    pending = [
        file
        for file in files.values()
        if tuple(file.path.split("/"))[:-1] == directory
        and may_be_a_script(workspace, file)
    ]
    reached = {file.path for file in pending}
    if not pending:
        return reached
    imports = imports_of_files(workspace)
    while pending:
        found = imports[pending.pop().path]
        for file in files.values():
            if file.path not in reached and (
                parts_of(file.path) in found.relative
                or not found.absolute.isdisjoint(_names_of(file))
            ):
                reached.add(file.path)
                pending.append(file)
    return reached


def imports_of_files(workspace: Workspace) -> dict[str, ImportsOfFile]:
    if "imports of files" not in workspace.analysis_cache:
        workspace.analysis_cache["imports of files"] = {
            path: imports_of(path, file.tree) for path, file in workspace.files.items()
        }
    return workspace.analysis_cache["imports of files"]


def _names_of(file: SourceFile) -> set[str]:
    names = names_the_path_may_be_imported_as(file.path)
    for path in file.paths_through_links:
        names |= names_the_path_may_be_imported_as(path)
    return names


def may_be_a_script(workspace: Workspace, file: SourceFile) -> bool:
    if _only_runs_in_a_package(workspace, file):
        return False
    if without_suffix(file.path).rpartition("/")[2] in ("main", "__main__"):
        return True
    if any(_is_main_guard(node) for node in file.tree.body):
        return True
    imports = imports_of_files(workspace).values()
    names = _names_of(file)
    place = parts_of(file.path)
    return not any(
        place in found.relative or not names.isdisjoint(found.absolute)
        for found in imports
    )


def _only_runs_in_a_package(workspace: Workspace, file: SourceFile) -> bool:
    """A relative import directly in the module raises ImportError in a script, unless the script sets `__package__`."""
    return "__package__" not in words_of_code_in(workspace, file) and any(
        isinstance(statement, ast.ImportFrom) and statement.level > 0
        for statement in file.tree.body
    )


def _is_main_guard(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.If) and any(
        isinstance(n, ast.Name) and n.id == "__name__" for n in ast.walk(statement.test)
    )
