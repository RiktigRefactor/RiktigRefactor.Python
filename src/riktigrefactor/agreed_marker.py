"""The marker that all other files of a project that import one take from the same place, for Add Override Marker, and how
one more file can import it.

What the other files do only says what the project prefers. That the import works in the file is proven here, and by
marker_modules.py, whichever files have it: a test may use what users of the package do not get.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor.adding_imports import imports_may_be_lazy
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.import_roots import imports_of_files, may_be_a_script
from riktigrefactor.imports_of_another_file import (
    file_that_a_new_import_may_mean,
    is_shown_to_be_importable,
)
from riktigrefactor.module_import_effects import module_imported_from
from riktigrefactor.override_markers import (
    SPELLING,
    is_certainly_a_marker,
    typing_has_it_on_every_version,
)
from riktigrefactor.python_version import directories_around, versions_declared
from riktigrefactor.semantics import OccurrenceRole
from riktigrefactor.source_files import parts_of, with_parents
from riktigrefactor.spelled_names import words_of_code_in
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

_FILES_THAT_SAY_WHAT_IS_INSTALLED = ("setup.py", "setup.cfg", "pyproject.toml")


@dataclass(frozen=True)
class AgreedMarker:
    module: str
    """By its full name."""
    name: str
    bound_name: str
    is_imported_relatively: bool = False
    """By each file of the package that holds the module."""


@dataclass(frozen=True)
class _MarkerImported:
    file: SourceFile
    module: str
    name: str
    bound_name: str
    is_relative: bool

    @property
    def what(self) -> tuple[str, str, str]:
        return self.module, self.name, self.bound_name


class MarkersDifferError(Exception):
    """The files do not agree; the message says which imports they have."""


class ImportMayFailError(Exception):
    """The import may not work in the file; the message says why."""


def agreed_marker(context: AnalyzedWorkspace, file: SourceFile) -> AgreedMarker | None:
    """None when no other file imports a marker. Raises `MarkersDifferError`."""
    found = [one for one in _imports_of_markers(context) if one.file.path != file.path]
    modules = {one.module for one in found}
    # A module that gives its marker on to others is no user of it.
    users = [one for one in found if one.file.module_key not in modules]
    first_with = {one.what: one for one in reversed(users)}
    if len(first_with) > 1:
        [one, other] = sorted(first_with.values(), key=lambda one: one.file.path)[:2]
        raise MarkersDifferError(
            f"{one.file.path} has `{_text_of(one)}`, and {other.file.path} has `{_text_of(other)}`"
        )
    if not users:
        return None
    [(module, name, bound_name)] = first_with
    in_the_package = [
        one.is_relative
        for one in users
        if one.file.module_key.partition(".")[0] == module.partition(".")[0]
    ]
    return AgreedMarker(
        module, name, bound_name, bool(in_the_package) and all(in_the_package)
    )


def typing_certainly_has_it(context: AnalyzedWorkspace, file: SourceFile) -> bool:
    """Where the project declares no versions of Python, the one that is checked counts, unless another file has a marker
    that is not from `typing`: that is only of use for older versions.
    """
    if not typing_has_it_on_every_version(context, file):
        return False
    if versions_declared(context.workspace.root, file.path) is not None:
        return True
    return all(
        one.module == "typing"
        for one in _imports_of_markers(context)
        if one.file.path != file.path
    ) and not any(
        _has_a_marker_for_older_versions(context, other)
        for other in context.workspace.files.values()
        if other.path != file.path
    )


def _has_a_marker_for_older_versions(
    context: AnalyzedWorkspace, file: SourceFile
) -> bool:
    """By its spelling, wherever it is: an import of the name from `typing` that is in a branch or a function, which is a
    way out for versions without it, one from `typing_extensions` or from a file of the workspace, or the attribute of
    `typing_extensions`. A module that defines a fallback itself and has no decorator only offers a marker, and shows no
    use of it.
    """
    if SPELLING not in file.text:
        return False
    nodes = list(ast.walk(file.tree))
    defines_one = any(
        isinstance(node, ast.FunctionDef) and node.name == SPELLING for node in nodes
    )
    if defines_one and not any(getattr(node, "decorator_list", None) for node in nodes):
        return False
    in_the_workspace = {parts_of(path)[-1] for path in context.workspace.files}
    imports_typing_extensions = False
    has_the_attribute = False
    for node in nodes:
        if isinstance(node, ast.Import):
            imports_typing_extensions |= any(
                alias.name == "typing_extensions" for alias in node.names
            )
        elif isinstance(node, ast.Attribute):
            has_the_attribute |= node.attr == SPELLING
        elif isinstance(node, ast.ImportFrom) and any(
            alias.name == SPELLING for alias in node.names
        ):
            module = node.module or ""
            if node.level or module == "typing_extensions":
                return True
            if module == "typing" and node not in file.tree.body:
                return True
            if module.rpartition(".")[2] in in_the_workspace:
                return True
    return imports_typing_extensions and has_the_attribute


def _text_of(one: _MarkerImported) -> str:
    return text_of_import(one.module, one.name, one.bound_name)


def text_of_import(module: str, name: str, bound_name: str) -> str:
    binding = name if name == bound_name else f"{name} as {bound_name}"
    return f"from {module} import {binding}"


def _imports_of_markers(context: AnalyzedWorkspace) -> list[_MarkerImported]:
    found: list[_MarkerImported] | None = context.cache.get("imports of markers")
    if found is None:
        found = context.cache["imports of markers"] = list(
            _find_imports_of_markers(context)
        )
    return found


def _find_imports_of_markers(context: AnalyzedWorkspace) -> Iterator[_MarkerImported]:
    """Of the statements directly in each module: one in a branch, or in a function, is a way out of that file alone, or
    never runs, as under `if TYPE_CHECKING:`.
    """
    is_marker: dict[object, bool] = {}
    for file in context.workspace.files.values():
        module = context.bindings.module_of_file(file.path)
        for statement in file.tree.body:
            if not isinstance(statement, ast.ImportFrom):
                continue
            for alias in statement.names:
                sources = [
                    occurrence
                    for occurrence in module.occurrences_of_node(alias)
                    if occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME
                ]
                if len(sources) != 1 or sources[0].alternatives:
                    continue
                symbol = sources[0].symbol
                if symbol not in is_marker:
                    is_marker[symbol] = is_certainly_a_marker(context, symbol)
                if is_marker[symbol]:
                    yield _MarkerImported(
                        file,
                        symbol.module,
                        alias.name,
                        alias.asname or alias.name,
                        statement.level > 0,
                    )


# ---- the import in the file ------------------------------------------------------------------------------------------


class ImportFromModuleOfTheWorkspace:
    """How the file can write the import, so that it certainly finds the module, wherever Python runs the file from."""

    def __init__(
        self,
        context: AnalyzedWorkspace,
        file: SourceFile,
        header: list[ast.stmt],
        marker: AgreedMarker,
    ) -> None:
        """`header`: the statements that certainly run before the import."""
        self.context = context
        self.file = file
        self.marker = marker
        self.module_file = context.workspace.modules[marker.module]
        self.header = header
        if imports_may_be_lazy(context, file):
            self.header = []
        self._check_package_is_there()

    def text(self) -> str:
        """In the form that the project prefers, where that certainly works, and else in the other. Raises
        `ImportMayFailError`.
        """
        absolute = self.marker.module
        relative = self._relative_name()
        why_not = {
            absolute: self._why_absolute_may_fail(),
            relative: self._why_relative_may_fail(relative),
        }
        names = [absolute, relative]
        if self.marker.is_imported_relatively:
            names.reverse()
        for name in names:
            if name is not None and why_not[name] is None:
                return text_of_import(name, self.marker.name, self.marker.bound_name)
        raise ImportMayFailError(str(why_not[absolute]))

    def _check_package_is_there(self) -> None:
        """The package that holds the module is one that holds the file too, or that the file imports already. So it is
        loaded, whatever it does, and whoever has the file has it. Nobody may have `shop.tests` where `shop` is.
        """
        for one in (self.file, self.module_file):
            if one.paths_through_links:
                raise ImportMayFailError(f"a link leads to {one.path}")
        package = self.module_file.containing_package_name
        if not package:
            self._check_module_is_there()
            return
        loaded = with_parents(self.file.containing_package_name)
        for statement in self.header:
            for module in modules_imported_by(self.file, statement):
                loaded |= with_parents(module)
        if package not in loaded:
            raise ImportMayFailError(
                f"{self.file.path} is outside the package {package}, and imports nothing from it at the top, so it may run "
                "where that is not there"
            )

    def _check_module_is_there(self) -> None:
        """A module outside packages is found from its own directory, where the project does not install its files."""
        if parts_of(self.file.path)[:-1] != parts_of(self.module_file.path)[:-1]:
            raise ImportMayFailError(
                f"{self.module_file.path} is in no package, and {self.file.path} is in another directory"
            )
        root = self.context.workspace.root.resolve()
        for directory in directories_around((root / self.file.path).parent, root):
            for name in _FILES_THAT_SAY_WHAT_IS_INSTALLED:
                if (directory / name).is_file():
                    raise ImportMayFailError(
                        f"{self.module_file.path} is in no package, so {name} decides whether it is installed with "
                        f"{self.file.path}"
                    )
        if not self._is_run_next_to_other_modules():
            raise ImportMayFailError(
                f"{self.file.path} imports no other module of its directory at the top, and no file imports it, so it may be "
                f"a program that runs without {self.module_file.path}"
            )

    def _is_run_next_to_other_modules(self) -> bool:
        workspace = self.context.workspace
        directory = parts_of(self.file.path)[:-1]
        for statement in self.header:
            for module in modules_imported_by(self.file, statement):
                imported = workspace.modules.get(module)
                if (
                    imported is not None
                    and module not in STANDARD_LIBRARY_MODULES
                    and parts_of(imported.path) == (*directory, module)
                ):
                    return True
        return any(
            self.file.module_name in imports.absolute
            for path, imports in imports_of_files(workspace).items()
            if path != self.file.path
        )

    # ---- by the full name --------------------------------------------------------------------------------------

    def _why_absolute_may_fail(self) -> str | None:
        name = self.marker.module
        top = name.partition(".")[0]
        if top in STANDARD_LIBRARY_MODULES:
            return f"{top} is also the name of a module of Python"
        if self._may_mean_another_file(name):
            return f"{name} may mean another file"
        if "." not in name and not self.module_file.is_package_initializer:
            return None  # next to the file; see _check_module_is_there
        for statement in self.header:
            if isinstance(statement, ast.Import) or not getattr(statement, "level", 0):
                for module in modules_imported_by(self.file, statement):
                    if (
                        module.partition(".")[0] == top
                        and module in self.context.workspace.modules
                    ):
                        return None
        if not is_shown_to_be_importable(self.context, self.module_file):
            return f"no file shows that {top} can be imported by that name"
        return self._why_not_only_a_part_of_its_package()

    def _may_mean_another_file(self, name: str) -> bool:
        roots = self.context.bindings.meanings.roots
        files = self.context.workspace.files.values()
        for one in with_parents(name):
            if roots.other_modules(self.file, one, False):
                return True
            with_the_name = [file for file in files if file.module_name == one]
            if len(with_the_name) > 1 or any(
                file_that_a_new_import_may_mean(self.context, self.file, file)
                for file in with_the_name
            ):
                return True
        return False

    # ---- by a relative one -------------------------------------------------------------------------------------

    def _relative_name(self) -> str | None:
        """Such as `.._override`; None for a file that is outside the outermost package of the module."""
        package = self.file.containing_package_name
        module = self.marker.module
        if not package or package.partition(".")[0] != module.partition(".")[0]:
            return None
        around, levels = package, 1
        while around != module and not module.startswith(f"{around}."):
            around, levels = around.rpartition(".")[0], levels + 1
        return "." * levels + module[len(around) + 1 :]

    def _why_relative_may_fail(self, name: str | None) -> str | None:
        if name is None:
            return "it is in another package"
        rest = name.lstrip(".")
        levels = len(name) - len(rest)
        directory = parts_of(self.file.path)
        if not self.file.is_package_initializer:
            directory = directory[:-1]
        place = directory[: len(directory) - levels + 1]
        if rest:
            place += tuple(rest.split("."))
        if place != parts_of(self.module_file.path):
            return "the directories do not match the names"
        if not self._code_uses_dunder_package() and any(
            isinstance(statement, ast.ImportFrom) and statement.level >= levels
            for statement in self.header
        ):
            return None
        return self._why_not_only_a_part_of_its_package()

    # ---- how the file is run -----------------------------------------------------------------------------------

    def _why_not_only_a_part_of_its_package(self) -> str | None:
        """Something in the workspace imports the file, and by nothing but its full name, or relative to it."""
        path = self.file.path
        workspace = self.context.workspace
        if self.file.module_name is None:
            return f"{path} has no module name"
        if "." not in self.file.module_name and not self.file.is_package_initializer:
            return f"{path} is in no package"
        if (
            self._code_uses_dunder_package()
            or self.file.text.startswith("#!")
            or may_be_a_script(workspace, self.file)
        ):
            return f"{path} may run as a script, which finds modules next to it, and not its own package"
        naming = self._file_that_names_the_path()
        if naming is not None:
            return f"{naming} names {path.rpartition('/')[2]}, and may run it as a script, which does not find its own package"
        roots = self.context.bindings.meanings.roots
        around = with_parents(self.file.module_name)
        for importer, imports in imports_of_files(workspace).items():
            for name in sorted(imports.absolute):
                other = roots.other_modules(workspace.file(importer), name, False)
                for module in sorted(other & around):
                    return f"{importer} may import {module} by the name {name}"
        return None

    def _code_uses_dunder_package(self) -> bool:
        return "__package__" in words_of_code_in(self.context.workspace, self.file)

    def _file_that_names_the_path(self) -> str | None:
        """A string with the name of the file, as in `subprocess.run([sys.executable, "shop/report.py"])`."""
        name = self.file.path.rpartition("/")[2]
        for other in self.context.workspace.files.values():
            if name in other.text and any(
                isinstance(node, ast.Constant)
                and isinstance(node.value, (str, bytes))
                and name.encode() in _as_bytes(node.value)
                for node in ast.walk(other.tree)
            ):
                return other.path
        return None


def _as_bytes(text: str | bytes) -> bytes:
    return text if isinstance(text, bytes) else text.encode("utf-8", "replace")


def modules_imported_by(file: SourceFile, statement: ast.stmt) -> list[str]:
    """By name, without what may be only a name in the module, as `b` in `from a import b`."""
    if getattr(statement, "is_lazy", False):
        return []
    if isinstance(statement, ast.Import):
        return [alias.name for alias in statement.names]
    if isinstance(statement, ast.ImportFrom):
        return [module_imported_from(file, statement)]
    return []
