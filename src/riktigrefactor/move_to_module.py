"""Move to Module: moves a module-level function into another existing module and updates the imports of it and in it.

The specification's refactorings/move-static-member.md, narrowed to module-level functions; see docs/move-to-module.md.
A file gains an import of a module that it does not already import, or stops importing one, only when that cannot do
anything observable.
"""

from __future__ import annotations

import argparse
import ast
import keyword
from collections.abc import Callable
from typing import Tuple, Union

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_uses_of_the_spelling_outside_the_binding_model,
    uses_of_sys_modules,
)
from riktigrefactor.function_definitions import (
    has_decorator_or_annotation,
    has_only_constant_defaults,
)
from riktigrefactor.imported_files import files_imported_by, modules_named_by
from riktigrefactor.imports_of_another_file import (
    why_a_new_import_in_the_file_may_fail,
    why_a_new_import_may_fail,
)
from riktigrefactor.inline_function import FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME
from riktigrefactor.listed_files import check_nothing_lists_files
from riktigrefactor.members_with_a_role import role_of_global
from riktigrefactor.module_import_effects import (
    from_import_calls_getattr_of,
    imports_that_may_reach_by_another_module_name,
    names_of_submodules,
    why_first_import_may_have_effects,
    why_import_may_have_effects,
)
from riktigrefactor.names_in_strings import (
    find_access_by_spelling,
    global_may_be_rebound,
)
from riktigrefactor.names_set_from_outside import (
    why_builtin_may_be_hidden_in,
    why_global_may_be_set_from_outside,
    why_new_global_is_used_elsewhere,
)
from riktigrefactor.protocol import (
    ALLOW_IMPORT_CHANGES_OPTION,
    CREATE_TARGET_OPTION,
    MoveToModuleRequest,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    Result,
    Success,
    TextEdit,
    experimental_refactoring,
    true_or_false_option,
)
from riktigrefactor.refactoring_descriptor import (
    AtCursor,
    RefactoringDescriptor,
    required_name,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    analyze_workspace,
    attribute_names_spelled_by,
)
from riktigrefactor.source_files import (
    names_the_path_may_be_imported_as,
    without_suffix,
)
from riktigrefactor.source_statements import (
    lines_of_statement,
    newline_of,
    start_including_comments_above,
    statement_fills_its_lines,
    statement_start,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.strings_as_types import check_no_string_names_as_a_type
from riktigrefactor.suspect_calls import may_use_a_stored_suspect, suspect_used_by
from riktigrefactor.target_python import DoesNotCompileError
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace, module_name_for_path


class MoveToModuleCodes:
    """The refusal codes of Move to Module."""

    NOT_A_MODULE_FUNCTION = "not-a-module-function"
    TARGET_NOT_USABLE = "target-module-not-usable"
    DEFINITION_TIME_BEHAVIOR = "definition-time-behavior"
    BODY_DEPENDS_ON_ITS_MODULE = "body-depends-on-its-module"
    MODULE_NAME_TAKEN = "module-name-taken"
    FUNCTION_USED_AS_VALUE = "function-used-as-value"
    NEW_IMPORT_NEEDED = "new-import-needed"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"


IMPORT_CHANGE_WARNING = "import-change"
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_FunctionNode = Union[ast.FunctionDef, ast.AsyncFunctionDef]
_ImportToRewrite = Tuple[SourceFile, ast.ImportFrom, ast.alias]
_FUNCTIONS_THAT_SEE_THE_MODULE = SuspectPaths(
    *FUNCTIONS_THAT_SEE_THE_RUNNING_FRAME.paths,
    "builtins.__import__",
    "builtins.compile",
)
_ATTRIBUTES_GIVING_THE_FILE = frozenset({"co_filename", "f_code"})
_LOGGING_METHOD_NAMES = frozenset(
    {
        "debug",
        "info",
        "warning",
        "warn",
        "error",
        "exception",
        "critical",
        "log",
        "findCaller",
    }
)
_FUNCTIONS_THAT_RECORD_THE_MODULE = SuspectPaths(
    "warnings.warn",
    *(f"logging.{name}" for name in _LOGGING_METHOD_NAMES),
)
_METHODS_THAT_RECORD_THE_MODULE = SuspectPaths(
    *(f"*.{name}" for name in _LOGGING_METHOD_NAMES)
)


@experimental_refactoring
def move_to_module(request: MoveToModuleRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    return _Move(workspace, request).run()


class _Move:
    def __init__(self, workspace: Workspace, request: MoveToModuleRequest) -> None:
        self.creates_target = (
            request.create_target and request.target not in workspace.modules
        )
        path = ""
        if self.creates_target:
            path = path_of_new_module(
                workspace, workspace.file(request.file), request.target
            )
            workspace = workspace.with_texts({path: ""})
        self.workspace = workspace
        self.context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
        if self.creates_target:
            check_nothing_lists_files(self.context, path)
        self.bindings: WorkspaceBindings = self.context.bindings
        self.source = workspace.file(request.file)
        self.function, self.symbol = self._function_at(
            self.source.offset_of_position(request.position)
        )
        self.location = self.source.location_of_node(self.function)
        self.target = self._target_module(request.target)
        self.new_symbol = Symbol(
            SymbolKind.BINDING, self.target.module_key, (), self.symbol.name
        )
        self.allow_import_changes = request.allow_import_changes
        self.warnings: list[RefactoringWarning] = []
        self.import_changes: list[tuple[str, str, str]] = []
        """Each file that would import the target without an earlier import of it, or stop importing the source: its
        path, the change, and the module whose first import must then be unobservable."""
        self.imports_to_copy: dict[
            int, tuple[ast.Import | ast.ImportFrom, list[ast.alias]]
        ] = {}
        """The source's import statements, by id, and the aliases of each that the target is to import too."""

    def refuse(self, code: str, message: str) -> RefusalError:
        return RefusalError(code, message, self.location)

    def run(self) -> Result:
        self._check_definition()
        self._check_body()
        self._check_name_is_free_in_target()
        for file in (self.source, self.target):
            for other, statement in imports_that_may_reach_by_another_module_name(
                self.workspace, file, self.symbol.name
            ):
                raise RefusalError(
                    RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                    f"This import may reach {self.symbol.name} of {file.path} by a shorter module name, as when a "
                    "directory above it is an import root, which Move to Module cannot follow.",
                    other.location_of_node(statement),
                )
        imports_to_rewrite, source_needs_import = self._check_references()
        self._check_imports_to_copy()
        for symbol in (self.symbol, self.new_symbol):
            for _, description, where in find_access_by_spelling(
                self.context, [symbol]
            ):
                raise RefusalError(
                    MoveToModuleCodes.DYNAMIC_ACCESS_POSSIBLE,
                    f"{description} may use {symbol.name} by its spelling.",
                    where,
                )
        for description, where in find_uses_of_the_spelling_outside_the_binding_model(
            self.context, self.symbol.name
        ):
            raise RefusalError(
                MoveToModuleCodes.DYNAMIC_ACCESS_POSSIBLE,
                f"{description} may mean {self.symbol.name}.",
                where,
            )
        edits = self._edits(imports_to_rewrite, source_needs_import)
        self._check_import_changes_are_unobservable(edits)
        self._verify(edits)
        moved = warnings_about(
            self.context,
            self.symbol,
            f"may not find it there: it is now in {self.target.module_name}",
        )
        return Success(self.workspace.root_text, edits, (*self.warnings, *moved))

    def _function_at(self, offset: int) -> tuple[_FunctionNode, Symbol]:
        at_cursor = self.bindings.occurrences_at_cursor(self.source.path, offset)
        if not at_cursor:
            raise RefusalError(
                RefusalCodes.NO_SYMBOL, "There is no name at the cursor."
            )
        symbol = at_cursor[0].symbol
        definitions = self.bindings.binding_occurrences_of(symbol)
        if (
            symbol.is_module_global
            and symbol.module == self.source.module_key
            and len(definitions) == 1
            and definitions[0].role is OccurrenceRole.DEFINITION
            and definitions[0].node in self.source.tree.body
            and isinstance(definitions[0].node, _FUNCTION_NODES)
            and not symbol.name.startswith("__")
        ):
            if global_may_be_rebound(self.context, symbol):
                raise RefusalError(
                    MoveToModuleCodes.NOT_A_MODULE_FUNCTION,
                    f"Code in the workspace may rebind {symbol.name} at run time, so its calls may not reach this "
                    "function: eval, exec, compile, __import__, importlib.import_module, sys.modules, frames, "
                    "importing __main__, or an assignment to the module's attribute.",
                )
            return definitions[0].node, symbol
        raise RefusalError(
            MoveToModuleCodes.NOT_A_MODULE_FUNCTION,
            "The cursor is not on a function defined exactly once by a def directly in this file's module.",
        )

    def _target_module(self, name: str) -> SourceFile:
        target = self.workspace.modules.get(name)
        if target is None:
            raise RefusalError(
                MoveToModuleCodes.TARGET_NOT_USABLE,
                f"{name} is not a module of the workspace.",
                self.location,
                f"To create it next to {self.source.path}, set the option {CREATE_TARGET_OPTION} (--create-target).",
            )
        if (
            target is self.source
            or target.is_package_initializer
            or self.source.module_name is None
        ):
            raise self.refuse(
                MoveToModuleCodes.TARGET_NOT_USABLE,
                f"{name} is not another module of the workspace (not a package), or this file is not a module.",
            )
        if from_import_calls_getattr_of(target):
            raise self.refuse(
                MoveToModuleCodes.TARGET_NOT_USABLE,
                f"{name} defines __getattr__, which a from-import calls.",
            )
        self.files_that_must_not_be_imported = {self.source.path}
        self.files_that_must_not_be_imported |= {
            occurrence.file
            for occurrence in self.bindings.occurrences
            if self.bindings.may_use(occurrence, self.symbol)
        }
        reached = self._files_imported_by(target)
        if reached & self.files_that_must_not_be_imported:
            raise self.refuse(
                MoveToModuleCodes.TARGET_NOT_USABLE,
                f"{name} imports, perhaps indirectly, a module that uses the function: an import cycle.",
            )
        return target

    def _files_imported_by(self, file: SourceFile) -> set[str]:
        return files_imported_by(self.workspace, file)

    def _check_definition(self) -> None:
        function = self.function
        if has_decorator_or_annotation(function) or not has_only_constant_defaults(
            function.args
        ):
            raise self.refuse(
                MoveToModuleCodes.DEFINITION_TIME_BEHAVIOR,
                "A decorator, type parameter, annotation, or non-constant default is evaluated where the function is defined.",
            )
        if not statement_fills_its_lines(self.source, function):
            raise self.refuse(
                RefusalCodes.INVALID_SELECTION,
                "The function shares its lines.",
            )

    def _check_body(self) -> None:
        def depends(why: str) -> RefusalError:
            return self.refuse(
                MoveToModuleCodes.BODY_DEPENDS_ON_ITS_MODULE, f"The body {why}."
            )

        for node in [
            inner for statement in self.function.body for inner in ast.walk(statement)
        ]:
            if isinstance(
                node, (*_FUNCTION_NODES, ast.ClassDef, ast.Lambda, ast.GeneratorExp)
            ):
                raise depends(
                    "creates a function, class, lambda, or generator, which records its module"
                )
            if isinstance(node, (ast.Global, ast.Import, ast.ImportFrom)):
                raise depends("has a global declaration or an import")
            may_log = isinstance(node, ast.Call) and (
                getattr(node.func, "attr", getattr(node.func, "id", None))
                in _LOGGING_METHOD_NAMES
            )
            may_log = may_log or may_use_a_stored_suspect(
                self.context, self.source, node, _METHODS_THAT_RECORD_THE_MODULE
            )
            if may_log or suspect_used_by(
                self.context, self.source, node, _FUNCTIONS_THAT_RECORD_THE_MODULE
            ):
                raise depends("may log or warn, which records the module")
            if "f_globals" in attribute_names_spelled_by(node):
                raise depends("reads f_globals, which may be those of its module")
            if not _ATTRIBUTES_GIVING_THE_FILE.isdisjoint(
                attribute_names_spelled_by(node)
            ):
                raise depends("reads the code of a frame, which has the file's name")
            seen_by = suspect_used_by(
                self.context, self.source, node, _FUNCTIONS_THAT_SEE_THE_MODULE
            )
            if seen_by is not None:
                raise depends(
                    f"uses {seen_by.rstrip(',')}, which means something else in the other module"
                )
        start, end = (
            self.source.start_offset(self.function),
            self.source.end_offset(self.function),
        )
        own_scope = (
            self.bindings.module_of_file(self.source.path)
            .existing_scope_of(self.function)
            .path
        )
        for occurrence in self.bindings.occurrences_in_file(self.source.path):
            if (
                not (start <= occurrence.start_offset < end)
                or occurrence.node is self.function
            ):
                continue
            symbol = occurrence.symbol
            if symbol.kind is SymbolKind.ATTRIBUTE or (
                symbol.scope[: len(own_scope)] == own_scope and symbol.scope
            ):
                continue
            if (
                symbol == self.symbol
                or occurrence.role is OccurrenceRole.KEYWORD_ARGUMENT
            ):
                continue
            name = occurrence.source_name
            if name.startswith("__") and name.endswith("__"):
                raise depends(
                    f"uses {name}, which means something else in the other module"
                )
            if symbol.kind is SymbolKind.BUILTIN:
                if self._target_binds(name):
                    raise depends(
                        f"uses {name}, which means something else in the other module"
                    )
                for file in (self.source, self.target):
                    hidden = why_builtin_may_be_hidden_in(self.context, file, name)
                    if hidden is not None:
                        raise RefusalError(
                            MoveToModuleCodes.BODY_DEPENDS_ON_ITS_MODULE,
                            f"The body uses the builtin {name}, which a global of {file.path} may hide: {hidden[0]}.",
                            hidden[1] or self.location,
                        )
                continue
            if symbol.is_module_global and (
                self._is_the_same_import_in_both(name)
                or self._is_imported_from_the_target(name)
            ):
                continue
            if symbol.is_module_global and self.bindings.binding_occurrences_of(symbol):
                self._copy_import_of(name, depends)
                continue
            raise depends(f"uses {name}, which the other module does not have")

    def _copy_import_of(
        self, name: str, depends: Callable[[str], RefusalError]
    ) -> None:
        """Records that the target is to import the name the way the source does, before the function."""
        found = self._import_binding(self.source, name)
        if found is None:
            raise depends(
                f"uses {name}, which its module defines; move {name} first, or pass it as a parameter. The other "
                "module would have to import this one"
            )
        statement, alias = found
        imported = Symbol(SymbolKind.BINDING, self.source.module_key, (), name)
        if self.bindings.meanings.of_symbol(imported).certain is None:
            raise self.refuse(
                MoveToModuleCodes.NEW_IMPORT_NEEDED,
                f"The body uses {name}, and the import that binds it may mean another file in {self.target.path}.",
            )
        for file in (self.source, self.target):
            set_elsewhere = why_global_may_be_set_from_outside(self.context, file, name)
            if set_elsewhere is not None:
                raise RefusalError(
                    MoveToModuleCodes.BODY_DEPENDS_ON_ITS_MODULE,
                    f"The body uses {name}, which may be something else in {file.path}: {set_elsewhere[0]}.",
                    set_elsewhere[1] or self.location,
                )
        if self.source.tree.body.index(statement) > self.source.tree.body.index(
            self.function
        ):
            raise depends(
                f"uses {name}, which its module imports only after the function"
            )
        if (
            self._target_binds(name)
            or any(
                occurrence.source_name == name
                and occurrence.symbol.kind is not SymbolKind.ATTRIBUTE
                for occurrence in self.bindings.occurrences_in_file(self.target.path)
            )
            or f"{self.target.module_name}.{name}" in self.workspace.modules
            or name in names_of_submodules(self.workspace, self.target)
        ):
            raise depends(
                f"uses {name}, which the other module uses for something else"
            )
        if (
            isinstance(statement, ast.ImportFrom)
            and statement.level
            and (
                self.target.containing_package_name
                != self.source.containing_package_name
            )
        ):
            raise self.refuse(
                MoveToModuleCodes.NEW_IMPORT_NEEDED,
                f"The body uses {name}, which its module imports with a relative import that would mean another "
                "module in the other package.",
            )
        aliases = self.imports_to_copy.setdefault(id(statement), (statement, []))[1]
        if alias not in aliases:
            aliases.append(alias)

    def _is_imported_from_the_target(self, name: str) -> bool:
        """The source imports the name from the target, where it is a global defined once, under the same name."""
        if self._import_binding(self.source, name) is None:
            return False
        origin = self.bindings.origin_of(
            Symbol(SymbolKind.BINDING, self.source.module_key, (), name)
        )
        return (
            origin == Symbol(SymbolKind.BINDING, self.target.module_key, (), name)
            and len(self.bindings.binding_occurrences_of(origin)) == 1
            and not global_may_be_rebound(self.context, origin)
        )

    def _import_binding(
        self, file: SourceFile, name: str
    ) -> tuple[ast.Import | ast.ImportFrom, ast.alias] | None:
        """The import statement directly in the module that binds the name, and nothing else binds it."""
        symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
        definitions = self.bindings.binding_occurrences_of(symbol)
        if len(definitions) != 1 or global_may_be_rebound(self.context, symbol):
            return None
        for statement in file.tree.body:
            if (
                isinstance(statement, (ast.Import, ast.ImportFrom))
                and definitions[0].node in statement.names
            ):
                return statement, definitions[0].node
        return None

    def _target_binds(self, name: str) -> bool:
        symbol = Symbol(SymbolKind.BINDING, self.target.module_key, (), name)
        return bool(self.bindings.binding_occurrences_of(symbol))

    def _is_the_same_import_in_both(self, name: str) -> bool:
        origins = []
        for file in (self.source, self.target):
            symbol = Symbol(SymbolKind.BINDING, file.module_key, (), name)
            if self._import_binding(file, name) is None:
                return False
            origin = self.bindings.origin_of(symbol)
            if origin == symbol or global_may_be_rebound(self.context, origin):
                return False
            origins.append((origin.kind, origin.module, origin.name))
        return origins[0] == origins[1]

    def _check_imports_to_copy(self) -> None:
        for statement, aliases in self.imports_to_copy.values():
            copied = self._copied_import(statement, aliases)
            self._check_target_may_gain(copied)
            for alias in aliases:
                name = alias.asname or alias.name.partition(".")[0]
                symbol = Symbol(SymbolKind.BINDING, self.target.module_key, (), name)
                for _, description, where in find_access_by_spelling(
                    self.context, [symbol]
                ):
                    raise RefusalError(
                        MoveToModuleCodes.DYNAMIC_ACCESS_POSSIBLE,
                        f"{description} may use {name} by its spelling, which the other module would gain.",
                        where,
                    )
                for other, node in imports_that_may_reach_by_another_module_name(
                    self.workspace, self.target, name
                ):
                    raise RefusalError(
                        RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                        f"This import may reach {name}, which {self.target.path} would gain, by a shorter module name.",
                        other.location_of_node(node),
                    )
            reached = set()
            for module in modules_named_by(self.source, copied):
                imported = self.workspace.modules.get(module)
                if imported is not None:
                    reached |= {imported.path} | self._files_imported_by(imported)
            if reached & (self.files_that_must_not_be_imported | {self.target.path}):
                raise self.refuse(
                    MoveToModuleCodes.TARGET_NOT_USABLE,
                    f"The other module would need `{_text_of_import(copied)}`, which imports, perhaps indirectly, a module "
                    "that uses the function or the other module: an import cycle.",
                )
            self._check_import_is_unobservable(self.target, copied)

    def _check_target_may_gain(self, statement: ast.Import | ast.ImportFrom) -> None:
        """An import of a file of the workspace; one of Python or an installed package works wherever the target runs."""
        if isinstance(statement, ast.ImportFrom) and statement.level:
            modules = [self.source.module_name or ""]  # a file of its package
        elif isinstance(statement, ast.ImportFrom):
            modules = [statement.module or ""]
        else:
            modules = [alias.name for alias in statement.names]
        tops = {name.partition(".")[0] for name in self.workspace.modules}
        if tops.isdisjoint(name.partition(".")[0] for name in modules):
            return
        why = why_a_new_import_in_the_file_may_fail(self.context, self.target)
        if why is not None:
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME,
                f"{self.target.path} would need `{_text_of_import(statement)}`, which may fail: {why}.",
                self.location,
            )

    def _check_import_is_unobservable(
        self, file: SourceFile, statement: ast.Import | ast.ImportFrom
    ) -> None:
        """The file gains the import, which may be the first import of its modules."""
        reason = why_import_may_have_effects(self.workspace, file, statement)
        if reason is None:
            for use in uses_of_sys_modules(self.context):
                reason = f"{use.file.path} reads sys.modules, which lists the modules that have run"
                break
        if reason is not None:
            self._allow_or_refuse_import_change(
                f"{file.path} would need `{_text_of_import(statement)}`, which may be the first import of a module: {reason}."
            )

    def _check_import_changes_are_unobservable(
        self, edits: tuple[TextEdit, ...]
    ) -> None:
        """Running the target or the source for the first time, as it will be after the move, does nothing observable."""
        if not self.import_changes:
            return
        new_workspace = self.workspace.with_texts(self.workspace.apply_edits(edits))
        for path, change, module in self.import_changes:
            reason = why_first_import_may_have_effects(
                new_workspace, module, new_workspace.file(path)
            )
            if reason is None:
                for use in uses_of_sys_modules(self.context):
                    reason = f"{use.file.path} reads sys.modules, which lists the modules that have run"
                    break
            if reason is None:
                reason = self._why_a_package_attribute_may_be_read(module)
            if reason is not None:
                self._allow_or_refuse_import_change(
                    f"{path} would {change}, which may change whether its first import runs, and {reason}."
                )

    def _allow_or_refuse_import_change(self, why_it_may_be_observable: str) -> None:
        if self.allow_import_changes:
            self.warnings.append(
                RefactoringWarning(IMPORT_CHANGE_WARNING, why_it_may_be_observable)
            )
            return
        raise RefusalError(
            MoveToModuleCodes.NEW_IMPORT_NEEDED,
            why_it_may_be_observable,
            self.location,
            f"To change the import anyway, which can change behavior, set the option {ALLOW_IMPORT_CHANGES_OPTION} "
            "(--allow-import-changes).",
        )

    def _why_a_package_attribute_may_be_read(self, module: str) -> str | None:
        """Importing `a.b` sets `b` as an attribute of `a`, which code may rely on."""
        for submodule_name in module.split(".")[1:]:
            for file in self.workspace.files.values():
                if any(
                    isinstance(node, ast.Attribute) and node.attr == submodule_name
                    for node in ast.walk(file.tree)
                ):
                    return f"{file.path} reads .{submodule_name}, which the import sets"
        return None

    @staticmethod
    def _copied_import(
        statement: ast.Import | ast.ImportFrom, aliases: list[ast.alias]
    ) -> ast.Import | ast.ImportFrom:
        if isinstance(statement, ast.Import):
            return ast.Import(names=aliases)
        return ast.ImportFrom(
            module=statement.module, names=aliases, level=statement.level
        )

    def _check_name_is_free_in_target(self) -> None:
        name = self.symbol.name
        used_there = any(
            o.source_name == name and o.symbol.kind is not SymbolKind.ATTRIBUTE
            for o in self.bindings.occurrences_in_file(self.target.path)
        )
        if (
            used_there
            or self._target_binds(name)
            or self.bindings.occurrences_of(self.new_symbol)
            or why_new_global_is_used_elsewhere(self.context, self.target, name)
            or self.workspace.target.builtins_has(name)
            or f"{self.target.module_name}.{name}" in self.workspace.modules
            or name in names_of_submodules(self.workspace, self.target)
        ):
            raise self.refuse(
                MoveToModuleCodes.MODULE_NAME_TAKEN,
                f"The other module already has or uses the name {name}.",
            )
        check_no_string_names_as_a_type(self.context, name)
        for file in (self.source, self.target):
            role = role_of_global(self.context, file, name)
            if role is not None:
                raise self.refuse(
                    MoveToModuleCodes.MODULE_NAME_TAKEN,
                    f"{name} cannot move to another module: {role.why}.",
                )

    def _check_references(
        self,
    ) -> tuple[list[tuple[SourceFile, ast.ImportFrom, ast.alias]], bool]:
        imports_to_rewrite: list[_ImportToRewrite] = []
        source_needs_import = False
        definition_start = self.source.start_offset(self.function)
        definition_end = self.source.end_offset(self.function)
        for occurrence in self.bindings.occurrences:
            if not self.bindings.may_use(occurrence, self.symbol):
                continue
            file = self.context.file(occurrence.file)
            if occurrence.node is self.function:
                continue
            parent = self.context.parents.of(file, occurrence.node)
            if isinstance(occurrence.node, ast.alias):
                if occurrence.role is not OccurrenceRole.IMPORT_SOURCE_NAME:
                    continue
                if not (
                    isinstance(parent, ast.ImportFrom) and parent in file.tree.body
                ):
                    raise self.refuse(
                        MoveToModuleCodes.NEW_IMPORT_NEEDED,
                        f"{file.path} imports the function other than at module level.",
                    )
                if self.source.module_name not in modules_named_by(file, parent)[:1]:
                    raise self.refuse(
                        MoveToModuleCodes.NEW_IMPORT_NEEDED,
                        f"{file.path} imports the function through another module's import of it.",
                    )
                self._check_import_can_be_retargeted(file, parent)
                imports_to_rewrite.append((file, parent, occurrence.node))
                continue
            is_call = isinstance(parent, ast.Call) and parent.func is occurrence.node
            if (
                occurrence.role is not OccurrenceRole.READ
                or not is_call
                or occurrence.alternatives
            ):
                raise self.refuse(
                    MoveToModuleCodes.FUNCTION_USED_AS_VALUE,
                    f"{file.path} uses {self.symbol.name} other than by calling it by a name it imports or defines "
                    "(its __module__ would change).",
                )
            if (
                file is self.source
                and not definition_start <= occurrence.start_offset < definition_end
            ):
                source_needs_import = True
        if source_needs_import:
            before = self.source.tree.body[: self.source.tree.body.index(self.function)]
            self._check_already_imports_target(self.source, before)
        return imports_to_rewrite, source_needs_import

    def _check_already_imports_target(
        self, file: SourceFile, statements_before: list[ast.stmt]
    ) -> None:
        is_imported_already = any(
            self.target.module_name in modules_named_by(file, statement)
            and isinstance(statement, (ast.Import, ast.ImportFrom))
            for statement in statements_before
        )
        why = why_a_new_import_may_fail(
            self.context, file, self.target, is_imported_already
        )
        if why is not None:
            raise RefusalError(
                RefusalCodes.MODULE_MAY_HAVE_ANOTHER_NAME, why, self.location
            )
        if not is_imported_already:
            self.import_changes.append(
                (
                    file.path,
                    f"import {self.target.module_name}",
                    self.target.module_name,
                )
            )

    def _check_import_can_be_retargeted(
        self, file: SourceFile, statement: ast.ImportFrom
    ) -> None:
        if len(statement.names) == 1 and from_import_calls_getattr_of(self.source):
            raise self.refuse(
                MoveToModuleCodes.NEW_IMPORT_NEEDED,
                f"{self.source.path} defines __getattr__, which the from-import in {file.path} calls.",
            )
        before = file.tree.body[: file.tree.body.index(statement)]
        self._check_already_imports_target(file, before)
        source_stays_imported = len(statement.names) > 1 or any(
            self.source.module_name in modules_named_by(file, other) for other in before
        )
        if not source_stays_imported:
            self.import_changes.append(
                (
                    file.path,
                    f"stop importing {self.source.module_name}",
                    self.source.module_name,
                )
            )

    def _edits(
        self,
        imports_to_rewrite: list[_ImportToRewrite],
        source_needs_import: bool,
    ) -> tuple[TextEdit, ...]:
        source = self.source
        newline = newline_of(source.text)
        start, end = lines_of_statement(source, self.function)
        start = start_including_comments_above(source, self.function)
        moved = source.text[start:end].rstrip("\r\n") + newline
        target_newline = newline_of(self.target.text)
        moved = moved.replace(newline, target_newline)
        edits = self._target_edits(moved, target_newline)
        if source_needs_import:
            replacement = (
                f"from {self.target.module_name} import {self.symbol.name}{newline}"
            )
        else:
            replacement = ""
            following = source.text[end:]
            if following.strip():
                end += len(following) - len(following.lstrip("\r\n"))
            else:
                end = len(source.text)
                kept_text = source.text[:start].rstrip()
                start = len(kept_text) + len(newline) if kept_text else 0
        edits.append(self.workspace.edit(source.path, start, end, replacement))
        for file, statement, alias in imports_to_rewrite:
            edits.append(self._edit_retargeting(file, statement, alias))
        return tuple(edits)

    def _target_edits(self, moved: str, newline: str) -> list[TextEdit]:
        """Appends the function, and puts the imports to copy after the target's docstring and leading imports."""
        target = self.target
        imports = "".join(
            _text_of_import(self._copied_import(statement, aliases)) + newline
            for statement, aliases in sorted(
                self.imports_to_copy.values(), key=lambda found: found[0].lineno
            )
        )
        existing = target.text.rstrip()
        if not existing:
            text = imports + newline * 2 + moved if imports else moved
            return [self.workspace.edit(target.path, 0, len(target.text), text)]
        if not imports:
            return [
                self.workspace.edit(
                    target.path, len(existing), len(target.text), newline * 3 + moved
                )
            ]
        body = target.tree.body
        leading = 0
        if body and is_docstring(body[0]):
            leading = 1
        while leading < len(body) and isinstance(
            body[leading], (ast.Import, ast.ImportFrom)
        ):
            leading += 1
        if not body:
            insert_at, inserted = len(existing), imports
        elif leading == 0:
            insert_at, inserted = 0, imports + newline * 2
        else:
            previous = body[leading - 1]
            if not statement_fills_its_lines(target, previous):
                raise self.refuse(
                    MoveToModuleCodes.NEW_IMPORT_NEEDED,
                    f"There is no line in {target.path} to put the new imports on.",
                )
            insert_at = lines_of_statement(target, previous)[1]
            inserted = imports
            if is_docstring(previous):
                inserted = newline + imports
        if insert_at >= len(existing):
            return [
                self.workspace.edit(
                    target.path,
                    len(existing),
                    len(target.text),
                    newline + inserted + newline * 2 + moved,
                )
            ]
        return [
            self.workspace.edit(target.path, insert_at, insert_at, inserted),
            self.workspace.edit(
                target.path, len(existing), len(target.text), newline * 3 + moved
            ),
        ]

    def _edit_retargeting(
        self, file: SourceFile, statement: ast.ImportFrom, alias: ast.alias
    ) -> TextEdit:
        newline = newline_of(file.text)
        start, end = statement_start(file, statement), file.end_offset(statement)
        if not statement_fills_its_lines(file, statement):
            raise self.refuse(
                MoveToModuleCodes.NEW_IMPORT_NEEDED,
                f"The import in {file.path} shares its line.",
            )

        new_import = f"from {self.target.module_name} import {_text_of_alias(alias)}"
        others = [_text_of_alias(name) for name in statement.names if name is not alias]
        if others:
            old_module = "." * statement.level + (statement.module or "")
            new_import = (
                f"from {old_module} import {', '.join(others)}{newline}{new_import}"
            )
        return self.workspace.edit(file.path, start, end, new_import)

    def _verify(self, edits: tuple[TextEdit, ...]) -> None:
        """The function's tree is unchanged, and every use of it and of the body's names means what it did."""

        def failed(message: str) -> RefusalError:
            return self.refuse(RefusalCodes.INTERNAL_VERIFICATION_FAILED, message)

        new_texts = self.workspace.apply_edits(edits)
        new_workspace = self.workspace.with_texts(new_texts)
        for path, text in new_texts.items():
            try:
                self.workspace.target.check_compiles(path, text)
            except DoesNotCompileError as error:
                raise failed(f"{path} does not compile: {error}") from error
        new_bindings = analyze_workspace(new_workspace)
        moved = new_workspace.file(self.target.path).tree.body[-1]
        if syntax_trees.dump(moved) != syntax_trees.dump(self.function):
            raise failed("The moved function changed.")
        names_after = self._meanings_inside(
            new_bindings, new_workspace.file(self.target.path), moved
        )
        if names_after != self._meanings_inside(
            self.bindings, self.source, self.function
        ):
            raise failed("A name of the moved function means something else.")
        for path, old_file in self.workspace.files.items():
            new_file = new_workspace.file(path)
            old_function = self.function if path == self.source.path else None
            new_function = moved if path == self.target.path else None
            before = self._meanings_outside_imports(
                self.bindings, old_file, old_function
            )
            if before != self._meanings_outside_imports(
                new_bindings, new_file, new_function
            ):
                raise failed(f"A name in {path} means something else.")
        for path in self.workspace.files:
            old_uses = self._uses(self.bindings, path, self.symbol)
            if path == self.source.path:
                old_uses -= self._uses_inside(
                    self.bindings, self.source, self.function, self.symbol
                )
            new_uses = self._uses(new_bindings, path, self.new_symbol)
            if path == self.target.path:
                new_uses -= self._uses_inside(
                    new_bindings, new_workspace.file(path), moved, self.new_symbol
                )
            if old_uses != new_uses or self._uses(new_bindings, path, self.symbol):
                raise failed(
                    f"The calls in {path} do not all reach the moved function."
                )

    def _uses(self, bindings: WorkspaceBindings, path: str, symbol: Symbol) -> int:
        return sum(
            occurrence.role is OccurrenceRole.READ
            and bindings.origin_of(occurrence.symbol) == symbol
            for occurrence in bindings.occurrences_in_file(path)
        )

    def _uses_inside(
        self,
        bindings: WorkspaceBindings,
        file: SourceFile,
        function: _FunctionNode,
        symbol: Symbol,
    ) -> int:
        start, end = file.start_offset(function), file.end_offset(function)
        return sum(
            occurrence.role is OccurrenceRole.READ
            and bindings.origin_of(occurrence.symbol) == symbol
            and start <= occurrence.start_offset < end
            for occurrence in bindings.occurrences_in_file(file.path)
        )

    def _meanings_outside_imports(
        self, bindings: WorkspaceBindings, file: SourceFile, function: _FunctionNode
    ) -> list[tuple[object, ...]]:
        """What each name outside the function and the import statements means, with the moved function as its new self."""
        excluded = [
            (file.start_offset(statement), file.end_offset(statement))
            for statement in file.tree.body
            if isinstance(statement, (ast.Import, ast.ImportFrom))
            or statement is function
        ]
        meanings: list[tuple[object, ...]] = []
        for occurrence in bindings.occurrences_in_file(file.path):
            if any(start <= occurrence.start_offset < end for start, end in excluded):
                continue
            origin = bindings.origin_of(occurrence.symbol)
            if origin == self.symbol:
                origin = self.new_symbol
            scope_kinds = tuple(scope.kind for scope in origin.scope)
            meanings.append(
                (
                    occurrence.source_name,
                    occurrence.role,
                    origin.kind,
                    origin.module,
                    scope_kinds,
                    origin.name,
                )
            )
        return meanings

    def _meanings_inside(
        self, bindings: WorkspaceBindings, file: SourceFile, function: _FunctionNode
    ) -> list[tuple[object, ...]]:
        start, end = file.start_offset(function), file.end_offset(function)
        meanings: list[tuple[object, ...]] = []
        for occurrence in bindings.occurrences_in_file(file.path):
            if (
                not start <= occurrence.start_offset < end
                or occurrence.node is function
            ):
                continue
            origin = bindings.origin_of(occurrence.symbol)
            module = ""
            if origin.kind in (SymbolKind.EXTERNAL, SymbolKind.MODULE):
                module = origin.module
            meanings.append(
                (
                    occurrence.source_name,
                    occurrence.role,
                    origin.kind,
                    module,
                    origin.name,
                )
            )
        return meanings


def path_of_new_module(workspace: Workspace, source: SourceFile, name: str) -> str:
    """The file of the module that createTarget makes, next to the source; refuses one that may change other imports."""

    def unusable(why: str) -> RefusalError:
        return RefusalError(
            MoveToModuleCodes.TARGET_NOT_USABLE,
            f"Cannot create the module {name}: {why}.",
        )

    package, _, last = name.rpartition(".")
    if not all(
        part.isidentifier() and not keyword.iskeyword(part) for part in name.split(".")
    ):
        raise unusable("it is not a dotted name of identifiers")
    if source.module_name is None or package != source.containing_package_name:
        where = "a top-level module"
        if source.containing_package_name:
            where = f"in the package {source.containing_package_name}"
        raise unusable(
            f"a new module goes next to {source.path}, so it must be {where}"
        )
    directory = source.path.rpartition("/")[0]
    path = f"{directory}/{last}.py" if directory else f"{last}.py"
    if module_name_for_path(path, workspace.src_is_package)[0] != name:
        raise unusable(f"{path} would not be the module {name}")
    taken = [path, f"{path}w", without_suffix(path)]
    if any(
        other in workspace.files or (workspace.root / other).exists() for other in taken
    ):
        raise unusable(
            f"{path}, {path}w, or a directory {without_suffix(path)} already exists"
        )
    for other_name in names_the_path_may_be_imported_as(path):
        if "." not in other_name and (
            other_name in STANDARD_LIBRARY_MODULES
            or workspace.target.has_module(other_name)
        ):
            raise unusable(
                f"it may be imported as {other_name}, which would hide the module of that name"
            )
        for file in workspace.files.values():
            for node in ast.walk(file.tree):
                named = modules_named_by(file, node)
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    named = [node.value]
                if any(
                    module == other_name or module.startswith(f"{other_name}.")
                    for module in named
                ):
                    raise unusable(
                        f"{file.path}:{node.lineno} names {other_name}, which the new file may be imported as"
                    )
    if package:
        initializer = workspace.modules.get(package)
        if initializer is not None and any(
            (isinstance(node, ast.Name) and node.id == last)
            or (isinstance(node, ast.alias) and (node.asname or node.name) == last)
            for node in ast.walk(initializer.tree)
        ):
            raise unusable(
                f"{initializer.path} uses the name {last}, which importing the new module would set"
            )
    return path


def is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _add_move_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--target", required=True, help="the dotted name of the module to move it to"
    )
    command.add_argument(
        "--allow-import-changes",
        action="store_true",
        help="add or drop imports even where that may run a module's code at another time; this can change behavior",
    )
    command.add_argument(
        "--create-target",
        action="store_true",
        help="create the target module next to the file if it does not exist",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="move-to-module",
    help="move a module-level function to another module",
    location_kind=AtCursor(),
    request_class=MoveToModuleRequest,
    run=move_to_module,
    request_from_options=lambda location, options: MoveToModuleRequest(
        location.file,
        location.start,
        required_name(options, "target"),
        location.selection_pattern,
        true_or_false_option(options, ALLOW_IMPORT_CHANGES_OPTION),
        true_or_false_option(options, CREATE_TARGET_OPTION),
    ),
    add_command_line_options=_add_move_options,
    request_from_command_line=lambda location, arguments: MoveToModuleRequest(
        location.file,
        location.start,
        arguments.target,
        location.selection_pattern,
        arguments.allow_import_changes,
        arguments.create_target,
    ),
)


def _text_of_alias(alias: ast.alias) -> str:
    return alias.name if alias.asname is None else f"{alias.name} as {alias.asname}"


def _text_of_import(statement: ast.Import | ast.ImportFrom) -> str:
    names = ", ".join(_text_of_alias(alias) for alias in statement.names)
    if isinstance(statement, ast.Import):
        return f"import {names}"
    return f"from {'.' * statement.level}{statement.module or ''} import {names}"
