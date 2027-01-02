"""The import that gives a file the marker for a method that overrides another, for Add Override Marker.

Unlike an import for a type, it runs. So it must be certain that it works on every Python that the project accepts, that
it does nothing else, and that no code takes the new name for something else.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor.adding_imports import (
    edit_adding_lines,
    is_loaded_above,
    length_of_header,
    why_name_is_not_new,
)
from riktigrefactor.agreed_marker import (
    AgreedMarker,
    ImportFromModuleOfTheWorkspace,
    ImportMayFailError,
    MarkersDifferError,
    agreed_marker,
    text_of_import,
    typing_certainly_has_it,
)
from riktigrefactor.declared_dependencies import is_always_installed
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    uses_of_dynamic_builtins,
)
from riktigrefactor.implicit_submodules import submodules_that_the_program_may_miss
from riktigrefactor.import_path_changes import changes_to_the_import_path
from riktigrefactor.import_roots import files_run_from
from riktigrefactor.marker_modules import (
    ModuleMayDoMoreError,
    modules_loaded_by_the_module_of_a_marker,
)
from riktigrefactor.module_import_effects import (
    code_may_change_the_path_of_a_package,
    may_read_attribute,
    module_imported_from,
    names_of_submodules,
)
from riktigrefactor.modules_loaded_with_typing import MODULES_LOADED_BY
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_in_strings import (
    NameInText,
    find_code_in_strings_naming,
    path_naming_global,
)
from riktigrefactor.overridden_members import what_the_source_says
from riktigrefactor.override_markers import SPELLING
from riktigrefactor.protocol import Location, TextEdit
from riktigrefactor.python_version import versions_declared
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.source_files import parts_of
from riktigrefactor.type_checking_constant import where_type_checking_may_be_set
from riktigrefactor.workspace import SourceFile

_TYPING = "typing"
_TYPING_EXTENSIONS = "typing_extensions"
_PACKAGE_OF_TYPING_EXTENSIONS = "typing-extensions"
_ALWAYS_LOADED = {"sys"}
_SYS_MODULES = Symbol(SymbolKind.EXTERNAL, "sys", (), "modules")
_FIRST_TYPING_EXTENSIONS_WITH_IT = (4, 4)
_LOADS_THE_SAME_SUBMODULES = "dataclasses"
"""Like `typing_extensions`, it imports `inspect`, which loads `importlib.machinery`."""


class ImportNotCertainError(Exception):
    """The import cannot be added for certain; the message says why."""

    def __init__(self, why: str, where: Location | None = None) -> None:
        super().__init__(why)
        self.where = where


class NoMarkerToImportError(Exception):
    """No import of a marker certainly works; the message says why not the one that other files have, or that none has it."""


@dataclass(frozen=True)
class MarkerSource:
    text: str
    """Of the import statement."""
    bound_name: str
    loaded_modules: tuple[str, ...]
    """Of Python, or `typing_extensions`."""
    module_file: SourceFile | None = None
    """Where the module that it imports is one of the workspace."""


def marker_to_import(context: AnalyzedWorkspace, file: SourceFile) -> MarkerSource:
    """The one that all other files import, if that certainly works in this file, and else one of Python or of an installed
    package that every Python has that the project accepts.
    """
    why_not_the_agreed_one = "no other file imports a marker"
    try:
        agreed = agreed_marker(context, file)
        if agreed is not None:
            if agreed.module in context.workspace.modules:
                return _from_the_workspace(context, file, agreed)
            if _is_there(context, file, agreed.module):
                return _from_outside(agreed.module, agreed.bound_name)
            why_not_the_agreed_one = (
                f"the other files import a marker from {agreed.module}"
            )
    except MarkersDifferError as error:
        why_not_the_agreed_one = (
            f"the other files import markers from different places: {error}"
        )
    except (ImportMayFailError, ModuleMayDoMoreError) as error:
        why_not_the_agreed_one = (
            f"the import that the other files have may not work here: {error}"
        )
    for module in (_TYPING, _TYPING_EXTENSIONS):
        if _is_there(context, file, module):
            return _from_outside(module, SPELLING)
    raise NoMarkerToImportError(why_not_the_agreed_one)


def _from_outside(module: str, bound_name: str) -> MarkerSource:
    return MarkerSource(
        text_of_import(module, SPELLING, bound_name), bound_name, (module,)
    )


def _is_there(context: AnalyzedWorkspace, file: SourceFile, module: str) -> bool:
    """With a marker, on every Python that the project accepts."""
    if module == _TYPING:
        return typing_certainly_has_it(context, file)
    return module == _TYPING_EXTENSIONS and is_always_installed(
        context.workspace.root,
        file.path,
        _PACKAGE_OF_TYPING_EXTENSIONS,
        _FIRST_TYPING_EXTENSIONS_WITH_IT,
    )


def _from_the_workspace(
    context: AnalyzedWorkspace, file: SourceFile, agreed: AgreedMarker
) -> MarkerSource:
    workspace = context.workspace
    if code_may_change_the_path_of_a_package(workspace):
        raise ImportMayFailError(
            "code names __path__ or submodule_search_locations, which decides where the modules of a package are found, so the import may find "
            "another file"
        )
    header = file.tree.body[: length_of_header(file.tree.body)]
    text = ImportFromModuleOfTheWorkspace(context, file, header, agreed).text()
    module_file = workspace.modules[agreed.module]
    if (
        "TYPE_CHECKING" in module_file.text
        and where_type_checking_may_be_set(context) is not None
    ):
        raise ModuleMayDoMoreError("code may set typing.TYPE_CHECKING")
    loaded = modules_loaded_by_the_module_of_a_marker(
        module_file,
        _versions_accepted(context, file) | _versions_accepted(context, module_file),
        lambda version: is_always_installed(
            workspace.root,
            module_file.path,
            _PACKAGE_OF_TYPING_EXTENSIONS,
            _FIRST_TYPING_EXTENSIONS_WITH_IT,
            version,
        ),
    )
    return MarkerSource(
        text,
        agreed.bound_name,
        tuple(sorted(loaded - _ALWAYS_LOADED)),
        module_file,
    )


def _versions_accepted(
    context: AnalyzedWorkspace, file: SourceFile
) -> set[tuple[int, int]]:
    """By what the project declares; all since Python 3.5 where that cannot be read."""
    declared = versions_declared(context.workspace.root, file.path)
    if declared == ():
        declared = tuple((3, minor) for minor in range(5, 100))
    return {context.workspace.target.version, *(declared or ())}


class MarkerImport:
    """The import statement, which goes after the imports at the top of the file."""

    def __init__(
        self, context: AnalyzedWorkspace, file: SourceFile, source: MarkerSource
    ) -> None:
        self.context = context
        self.file = file
        self.source = source
        self.name = source.bound_name
        self.text = source.text
        self.index = length_of_header(file.tree.body)
        """Of the statement that it goes before."""
        self._check_name()
        for module in source.loaded_modules:
            why = self._why_loading_may_do_something(module)
            if why is not None:
                raise ImportNotCertainError(why)
        if source.module_file is not None:
            self._check_nothing_sees_the_module_loaded(source.module_file)

    def _why_loading_may_do_something(self, module: str) -> str | None:
        workspace = self.context.workspace
        if any(parts_of(path)[-1:] == (module,) for path in workspace.files):
            return f"{module} may be a file of the workspace"
        if is_loaded_above(self.context, self.file, module, self.index):
            return None
        hiding = self._file_that_may_hide_a_module_loaded_by(module)
        if hiding is not None:
            return f"importing {module} loads {parts_of(hiding)[-1]}, which may be {hiding} of the workspace"
        loads_the_same = {_TYPING_EXTENSIONS: _LOADS_THE_SAME_SUBMODULES}
        for missed in submodules_that_the_program_may_miss(
            workspace, loads_the_same.get(module, module)
        ):
            if not is_loaded_above(self.context, self.file, missed, self.index):
                return f"importing {module} can load {missed}, which code reads without importing it"
        asking = self._where_code_asks_what_is_loaded()
        if asking is not None:
            raise ImportNotCertainError(
                f"{asking[0].path} looks in sys.modules, where importing {module} may add modules",
                asking[0].location_of_node(asking[1]),
            )
        return None

    def _file_that_may_hide_a_module_loaded_by(self, module: str) -> str | None:
        """A file with the name of a module of Python that the import loads, in a directory that comes first on the import
        path when the file runs: the root, `src`, one that code puts there, or that of a script that runs the file. A
        change to the path that names no directory exactly is not taken to hide a module of Python (see
        docs/limitations.md).
        """
        workspace = self.context.workspace
        loaded = MODULES_LOADED_BY.get(module, frozenset())
        on_the_path = {
            change.directory for change in changes_to_the_import_path(self.context)
        }
        for path in sorted(workspace.files):
            *directory, name = parts_of(path)
            if name in loaded and (
                tuple(directory) in ((), ("src",))
                or tuple(directory) in on_the_path
                or self.file.path in files_run_from(workspace, tuple(directory))
            ):
                return path
        return None

    def _check_nothing_sees_the_module_loaded(self, module_file: SourceFile) -> None:
        """Python sets a module that it loads as an attribute of its package, where the program may have done without it."""
        module = module_file.module_key
        if is_loaded_above(self.context, self.file, module, self.index):
            return
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if isinstance(node, ast.Constant) and node.value == module:
                    raise ImportNotCertainError(
                        f"{file.path} spells the name of {module}, and may ask in sys.modules whether it is loaded",
                        file.location_of_node(node),
                    )
        package, _, name = module.rpartition(".")
        if package:
            self._check_nothing_sees_a_new_attribute(package, name)

    def _check_nothing_sees_a_new_attribute(self, package: str, name: str) -> None:
        """`name` is that of a module in the package, which Python sets when it loads it."""
        initializer = self.context.workspace.modules.get(package)
        names: set[str] = set()
        if initializer is not None:
            module = self.context.bindings.module_of_file(initializer.path)
            names = set(module.module_level_names)
        if name in names:
            raise ImportNotCertainError(
                f"{package} binds {name}, and loading {package}.{name} may bind it again"
            )
        looked_for = {name} if "__getattr__" in names else set()
        if not name.startswith("_"):
            looked_for.add("*")
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if may_read_attribute(node, name) or (
                    isinstance(node, ast.ImportFrom)
                    and module_imported_from(file, node) == package
                    and not looked_for.isdisjoint(alias.name for alias in node.names)
                ):
                    raise ImportNotCertainError(
                        f"{file.path} may read {name} of {package}, which loading {package}.{name} sets",
                        file.location_of_node(node),
                    )

    def _where_code_asks_what_is_loaded(self) -> tuple[SourceFile, ast.AST] | None:
        """`"re" in sys.modules`, `sys.modules.get("typing")`: the import loads a module, and that loads others."""
        target = self.context.workspace.target
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                    continue
                top = node.value.partition(".")[0]
                if top != _TYPING_EXTENSIONS and not target.is_of_the_standard_library(
                    top
                ):
                    continue
                parent = self.context.parents.of(file, node)
                asked: list[ast.expr] = []
                if isinstance(parent, ast.Compare):
                    asked = parent.comparators
                elif isinstance(parent, ast.Subscript):
                    asked = [parent.value]
                elif isinstance(parent, ast.Call):
                    asked = [getattr(parent.func, "value", parent.func)]
                if any(
                    what_the_source_says(self.context, file, one) == _SYS_MODULES
                    for one in asked
                ):
                    return file, node
        return self._where_code_may_ask_by_another_name()

    def _where_code_may_ask_by_another_name(self) -> tuple[SourceFile, ast.AST] | None:
        """`loaded = sys.modules`, and then `"typing" in loaded`, or `"typing" in sys.modules.keys()`: the name of a module
        that the import loads, anywhere in a file that uses `sys.modules`.
        """
        loaded = {
            name
            for module in self.source.loaded_modules
            for name in (module, *MODULES_LOADED_BY.get(module, ()))
        }
        for file in self.context.workspace.files.values():
            if "modules" not in file.text:
                continue
            nodes = list(ast.walk(file.tree))
            named = [
                node
                for node in nodes
                if isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.partition(".")[0] in loaded
            ]
            if named and any(
                isinstance(node, (ast.Name, ast.Attribute))
                and what_the_source_says(self.context, file, node) == _SYS_MODULES
                for node in nodes
            ):
                return file, named[0]
        return None

    # ---- the name ----------------------------------------------------------------------------------------------

    def _check_name(self) -> None:
        """Code that gets the module as a value is no reason to refuse: it could only list one more name, which is a
        limitation (see docs/limitations.md).
        """
        why = why_name_is_not_new(self.context, self.file, self.name)
        if why is None and self._is_name_of_a_submodule():
            why = "it is the name of a submodule", None
        if why is None:
            why = self._where_code_looks_for_it()
        if why is not None:
            raise ImportNotCertainError(
                f"{self.name} has to be a new name in {self.file.path}, and {why[0]}",
                why[1],
            )

    def _is_name_of_a_submodule(self) -> bool:
        """An entry of the directory, or a module that the workspace imports. Directories that code adds to `__path__`
        are not looked at.
        """
        workspace = self.context.workspace
        return f"{self.file.module_key}.{self.name}" in workspace.modules or (
            self.file.is_package_initializer
            and self.name in names_of_submodules(workspace, self.file).names
        )

    def _where_code_looks_for_it(self) -> tuple[str, Location | None] | None:
        """`getattr(module, "name", None)`, `"name" in globals()`, `plugin.name`, code for `exec` and a path such as
        `"shop.name"` find the import, where they found nothing before. A string in a list or a table is only the start of
        a name that is computed, which is a limitation.
        """
        symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), self.name)
        text = path_naming_global(self.context, symbol) or next(
            self._code_in_strings_that_names_the_module_and_it(), None
        )
        if text is not None:
            return f"{text.description} may name it", text.location
        for _, use in uses_of_dynamic_builtins(self.context):
            code = use.call.args[0] if use.call and use.call.args else None
            if isinstance(code, ast.Constant) and self.name in words_in_text(
                str(code.value)
            ):
                return f"the code for {use.description} may name it", use.location
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if self._looks_for_it(file, node):
                    return (
                        f"{file.text_of(node)} in {file.path} may look for it",
                        file.location_of_node(node),
                    )
        return None

    def _code_in_strings_that_names_the_module_and_it(self) -> Iterator[NameInText]:
        """The word alone says nothing, as in the argument `--override-channels` of a command."""
        module = parts_of(self.file.path)[-1:]
        for text in find_code_in_strings_naming(self.context, {self.name}):
            if text.words.issuperset(module):
                yield text

    def _looks_for_it(self, file: SourceFile, node: ast.AST) -> bool:
        if isinstance(node, ast.Constant) and node.value == self.name:
            parent = self.context.parents.of(file, node)
            return isinstance(parent, (ast.Call, ast.Subscript, ast.keyword)) or (
                isinstance(parent, ast.Compare) and parent.left is node
            )
        if isinstance(node, ast.Attribute) and node.attr == self.name:
            module = self.context.bindings.module_of_file(file.path)
            return any(
                occurrence.symbol.kind is SymbolKind.ATTRIBUTE
                for occurrence in module.occurrences_of_node(node)
            ) and not self._is_another_module(file, node.value)
        return self.name in getattr(node, "kwd_attrs", ())  # `case Shop(name=...)`

    def _is_another_module(self, file: SourceFile, node: ast.expr) -> bool:
        """Certainly, as in `typing.override`. One that is neither of Python nor of the workspace is not known."""
        found = self.context.bindings.meanings.of_expression(file, node).certain
        if found is None or found.name or found.module == self.file.module_key:
            return False
        return found.kind is SymbolKind.MODULE or (
            found.kind is SymbolKind.EXTERNAL
            and (
                found.module == _TYPING_EXTENSIONS
                or found.module
                in self.context.workspace.target.standard_library_modules()
            )
        )

    # ---- the change --------------------------------------------------------------------------------------------

    def edit(self) -> TextEdit:
        edit = edit_adding_lines(self.context, self.file, self.index, [self.text])
        if edit is None:
            before = self.file.tree.body[self.index - 1]
            raise ImportNotCertainError(
                "the last import at the top shares its line with other code",
                self.file.location_of_node(before),
            )
        return edit
