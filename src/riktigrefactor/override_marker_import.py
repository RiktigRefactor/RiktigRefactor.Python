"""The import that gives a file the marker for a method that overrides another, for Add Override Marker.

Unlike an import for a type, it runs. So it must be certain that it works on every Python that the project accepts, that
it does nothing else, and that no code takes the new name for something else.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from riktigrefactor.adding_imports import (
    edit_adding_lines,
    is_loaded_above,
    length_of_header,
    why_name_is_not_new,
)
from riktigrefactor.declared_dependencies import is_always_installed
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    uses_of_dynamic_builtins,
)
from riktigrefactor.implicit_submodules import submodules_that_the_program_may_miss
from riktigrefactor.module_import_effects import (
    names_of_submodules,
)
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_in_strings import (
    NameInText,
    find_code_in_strings_naming,
    path_naming_global,
)
from riktigrefactor.overridden_members import what_the_source_says
from riktigrefactor.override_markers import SPELLING, typing_has_it_on_every_version
from riktigrefactor.protocol import Location, TextEdit
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.source_files import parts_of
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.workspace import SourceFile

_TYPING_EXTENSIONS = "typing_extensions"
_SYS_MODULES = Symbol(SymbolKind.EXTERNAL, "sys", (), "modules")
_FIRST_TYPING_EXTENSIONS_WITH_IT = (4, 4)
_LOADS_THE_SAME_SUBMODULES = "dataclasses"
"""Like `typing_extensions`, it imports `inspect`, which loads `importlib.machinery`."""


class ImportNotCertainError(Exception):
    """The import cannot be added for certain; the message says why."""

    def __init__(self, why: str, where: Location | None = None) -> None:
        super().__init__(why)
        self.where = where


def module_that_has_a_marker(
    context: AnalyzedWorkspace, file: SourceFile
) -> str | None:
    """The one that the file can import on every Python that the project accepts."""
    if typing_has_it_on_every_version(context, file):
        return "typing"
    if is_always_installed(
        context.workspace.root,
        file.path,
        "typing-extensions",
        _FIRST_TYPING_EXTENSIONS_WITH_IT,
    ):
        return _TYPING_EXTENSIONS
    return None


class MarkerImport:
    """`from module import override`, which goes after the imports at the top of the file."""

    def __init__(
        self, context: AnalyzedWorkspace, file: SourceFile, module: str
    ) -> None:
        self.context = context
        self.file = file
        self.module = module
        self.text = f"from {module} import {SPELLING}"
        self.index = length_of_header(file.tree.body)
        """Of the statement that it goes before."""
        self._check_name()
        why = self._why_it_may_do_something()
        if why is not None:
            raise ImportNotCertainError(why)

    def _why_it_may_do_something(self) -> str | None:
        workspace = self.context.workspace
        if any(parts_of(path)[-1:] == (self.module,) for path in workspace.files):
            return f"{self.module} may be a file of the workspace"
        if is_loaded_above(self.context, self.file, self.module, self.index):
            return None
        loads_the_same = {_TYPING_EXTENSIONS: _LOADS_THE_SAME_SUBMODULES}
        for missed in submodules_that_the_program_may_miss(
            workspace, loads_the_same.get(self.module, self.module)
        ):
            if not is_loaded_above(self.context, self.file, missed, self.index):
                return f"importing {self.module} can load {missed}, which code reads without importing it"
        asking = self._where_code_asks_what_is_loaded()
        if asking is not None:
            raise ImportNotCertainError(
                f"{asking[0].path} looks in sys.modules, where importing {self.module} may add modules",
                asking[0].location_of_node(asking[1]),
            )
        return None

    def _where_code_asks_what_is_loaded(self) -> tuple[SourceFile, ast.AST] | None:
        """`"re" in sys.modules`, `sys.modules.get("typing")`: the import loads a module, and that loads others."""
        for file in self.context.workspace.files.values():
            for node in ast.walk(file.tree):
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                    continue
                top = node.value.partition(".")[0]
                if top not in STANDARD_LIBRARY_MODULES and top != _TYPING_EXTENSIONS:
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
        return None

    # ---- the name ----------------------------------------------------------------------------------------------

    def _check_name(self) -> None:
        """Code that gets the module as a value is no reason to refuse: it could only list one more name, which is a
        limitation (see docs/limitations.md).
        """
        why = why_name_is_not_new(self.context, self.file, SPELLING)
        if why is None and self._is_name_of_a_submodule():
            why = "it is the name of a submodule", None
        if why is None:
            why = self._where_code_looks_for_it()
        if why is not None:
            raise ImportNotCertainError(
                f"{SPELLING} has to be a new name in {self.file.path}, and {why[0]}",
                why[1],
            )

    def _is_name_of_a_submodule(self) -> bool:
        """An entry of the directory, or a module that the workspace imports. Directories that code adds to `__path__`
        are not looked at.
        """
        workspace = self.context.workspace
        return f"{self.file.module_key}.{SPELLING}" in workspace.modules or (
            self.file.is_package_initializer
            and SPELLING in names_of_submodules(workspace, self.file).names
        )

    def _where_code_looks_for_it(self) -> tuple[str, Location | None] | None:
        """`getattr(module, "name", None)`, `"name" in globals()`, `plugin.name`, code for `exec` and a path such as
        `"shop.name"` find the import, where they found nothing before. A string in a list or a table is only the start of
        a name that is computed, which is a limitation.
        """
        symbol = Symbol(SymbolKind.BINDING, self.file.module_key, (), SPELLING)
        text = path_naming_global(self.context, symbol) or next(
            self._code_in_strings_that_names_the_module_and_it(), None
        )
        if text is not None:
            return f"{text.description} may name it", text.location
        for _, use in uses_of_dynamic_builtins(self.context):
            code = use.call.args[0] if use.call and use.call.args else None
            if isinstance(code, ast.Constant) and SPELLING in words_in_text(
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
        for text in find_code_in_strings_naming(self.context, {SPELLING}):
            if text.words.issuperset(module):
                yield text

    def _looks_for_it(self, file: SourceFile, node: ast.AST) -> bool:
        if isinstance(node, ast.Constant) and node.value == SPELLING:
            parent = self.context.parents.of(file, node)
            return isinstance(parent, (ast.Call, ast.Subscript, ast.keyword)) or (
                isinstance(parent, ast.Compare) and parent.left is node
            )
        if isinstance(node, ast.Attribute) and node.attr == SPELLING:
            module = self.context.bindings.module_of_file(file.path)
            return any(
                occurrence.symbol.kind is SymbolKind.ATTRIBUTE
                for occurrence in module.occurrences_of_node(node)
            )
        return SPELLING in getattr(node, "kwd_attrs", ())  # `case Shop(name=...)`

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
