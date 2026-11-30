"""Remove unused import: deletes an import of a name that nothing uses, when not importing it cannot be observed.

See docs/remove-unused-import.md.
"""

import argparse
import ast
import copy
import importlib
import re
import sys
from collections.abc import Iterator
from types import ModuleType

from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    find_dynamic_access,
    find_uses_of_the_spelling_outside_the_binding_model,
)
from riktigrefactor.protocol import (
    DynamicAccess,
    Location,
    RefusalCodes,
    RefusalError,
    RemoveUnusedImportRequest,
    Result,
    Success,
    TextEdit,
    excluded_paths_from_options,
    returning_refusals,
)
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import OccurrenceRole, Symbol, analyze_workspace
from riktigrefactor.source_statements import lines_of_statement, statement_fills_its_lines
from riktigrefactor.verification import verify_edits
from riktigrefactor.workspace import SourceFile, Workspace
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor

_STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS = frozenset(
    """
    abc argparse ast bisect collections collections.abc contextlib copy dataclasses datetime decimal enum fractions
    functools heapq importlib importlib.resources io itertools json keyword math operator os os.path pathlib random re
    shutil statistics string subprocess symtable sys textwrap time tokenize types typing warnings
    """.split()
)
_PLATFORM_DEPENDENT_MODULES = frozenset({"os", "os.path", "sys", "time", "subprocess", "shutil", "signal"})


class RemoveUnusedImportCodes:
    """The refusal codes of Remove unused import (see refusal-codes.md)."""

    NOT_A_MODULE_LEVEL_IMPORT = "not-a-module-level-import"
    IMPORT_IS_USED = "import-is-used"
    IMPORT_MAY_HAVE_EFFECTS = "import-may-have-effects"
    IMPORT_LAYOUT_NOT_SUPPORTED = "import-layout-not-supported"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"
    EXCLUDED_FILE_IMPORTS_WORKSPACE = "excluded-file-imports-workspace"


ImportStatement = ast.Import | ast.ImportFrom


@returning_refusals
def remove_unused_import(request: RemoveUnusedImportRequest, workspace: Workspace) -> Result:
    check_selection_pattern(request, workspace)
    workspace = _without_excluded_files(workspace, workspace.file(request.file).path, request.excluded_paths)
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    statement, alias, symbol = _module_level_import_at(context, file, file.offset_of_position(request.position))
    _check_nothing_uses_the_name(context, file, symbol)
    _check_not_importing_is_unobservable(context, file, statement, alias)
    edit = _edit_removing_alias(workspace, file, statement, alias)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    _verify_only_the_alias_is_gone(file, new_workspace.file(file.path), statement, alias)
    return Success(workspace.root_text, (edit,))


def _without_excluded_files(workspace: Workspace, target_path: str, excluded_paths: tuple[str, ...]) -> Workspace:
    """The caller asserts that the excluded files are separate programs, which this import cannot affect.

    An excluded file that imports a workspace module would be part of the same program, so it is refused.
    """
    if not excluded_paths:
        return workspace
    prefixes = [workspace.relative_path(path.replace("\\", "/")).rstrip("/") for path in excluded_paths]

    def is_excluded(path: str) -> bool:
        return any(prefix in ("", ".") or path == prefix or path.startswith(f"{prefix}/") for prefix in prefixes)

    if is_excluded(target_path):
        raise RefusalError(RefusalCodes.INVALID_SELECTION, f"{target_path} is one of the excluded files.")
    kept = Workspace(workspace.root, [file for path, file in workspace.files.items() if not is_excluded(path)])
    for path, file in workspace.files.items():
        if is_excluded(path):
            _check_imports_no_workspace_module(kept, file)
    return kept


def _check_imports_no_workspace_module(workspace: Workspace, excluded_file: SourceFile) -> None:
    for node in ast.walk(excluded_file.tree):
        imported: list[str] = []
        if isinstance(node, ast.Import):
            imported = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = _module_imported_from(excluded_file, node)
            imported = [base, *(f"{base}.{alias.name}" for alias in node.names)]
        for name in imported:
            if _names_workspace_module(workspace, name):
                raise RefusalError(
                    RemoveUnusedImportCodes.EXCLUDED_FILE_IMPORTS_WORKSPACE,
                    f"The excluded file {excluded_file.path} imports {name} from the workspace, so it is not a separate program.",
                    excluded_file.location_of_node(node),
                )


def _names_workspace_module(workspace: Workspace, name: str) -> bool:
    """True for a workspace module, a package that holds one, or a module inside a workspace package."""
    parts = name.split(".")
    prefixes = {".".join(parts[: count]) for count in range(1, len(parts) + 1)}
    return any(module in prefixes or module.startswith(f"{name}.") for module in workspace.modules)


def _module_level_import_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> tuple[ImportStatement, ast.alias, Symbol]:
    for occurrence in context.bindings.occurrences_at_cursor(file.path, offset):
        if not isinstance(occurrence.node, ast.alias):
            continue
        for statement in file.tree.body:
            if isinstance(statement, (ast.Import, ast.ImportFrom)) and occurrence.node in statement.names:
                if isinstance(statement, ast.ImportFrom) and statement.module == "__future__":
                    break
                binding = next(
                    other
                    for other in context.bindings.module_of_file(file.path).occurrences_of_node(occurrence.node)
                    if other.role is OccurrenceRole.IMPORT_BINDING
                )
                return statement, occurrence.node, binding.symbol
    raise RefusalError(
        RemoveUnusedImportCodes.NOT_A_MODULE_LEVEL_IMPORT,
        "The cursor is not on a name that an import statement directly in the module binds (not from __future__).",
    )


def _check_nothing_uses_the_name(context: AnalyzedWorkspace, file: SourceFile, symbol: Symbol) -> None:
    def used(why: str) -> RefusalError:
        return RefusalError(RemoveUnusedImportCodes.IMPORT_IS_USED, f"{symbol.name} may be used: {why}.")

    if file.is_package_initializer:
        raise used("a package's __init__.py makes its imports available to the package's users")
    if len(context.bindings.occurrences_of(symbol)) != 1:
        raise used("the module uses or binds the name elsewhere")
    for occurrence in context.bindings.occurrences:
        if occurrence.file != file.path and symbol in context.bindings.alias_chain(occurrence.symbol):
            raise used(f"{occurrence.file} uses it through this module")
    for node in ast.walk(file.tree):
        if isinstance(node, ast.Name) and node.id == symbol.name:
            raise used("it is written in the module, such as in an annotation")
        if isinstance(node, ast.Constant) and node.value == symbol.name:
            raise used("a string of the module spells it, as __all__ would")
        annotation = getattr(node, "annotation", None) or getattr(node, "returns", None)
        if annotation is not None and _has_string_mentioning(annotation, symbol.name):
            raise used("a string annotation mentions it")
    for other, node in _imports_that_may_be_of(context.workspace, file):
        if isinstance(node, ast.ImportFrom) and any(alias.name in (symbol.name, "*") for alias in node.names):
            raise used(f"{other.path} may import it from this module")
    if _may_be_imported_by_another_file(context.workspace, file):
        for other in context.workspace.files.values():
            if any(isinstance(node, ast.Attribute) and node.attr == symbol.name for node in ast.walk(other.tree)):
                raise used(f"{other.path} reads an attribute with that name, perhaps from this module")
    _check_no_dynamic_access_can_reach(context, file, symbol)


def _check_no_dynamic_access_can_reach(context: AnalyzedWorkspace, file: SourceFile, symbol: Symbol) -> None:
    for access, description, where in find_dynamic_access(context, [symbol]):
        call = _call_of_function_at(context, where)
        if access is DynamicAccess.EVAL and call is not None and _runs_only_code_that_cannot_reach(call, symbol.name):
            continue
        if access in (DynamicAccess.IMPORT_MODULE, DynamicAccess.SYS_MODULES) and not _module_object_by_name_can_reach(
            context, access, call, file, symbol
        ):
            continue
        raise RefusalError(
            RemoveUnusedImportCodes.DYNAMIC_ACCESS_POSSIBLE, f"{description} may use {symbol.name} by its spelling.", where
        )


def _call_of_function_at(context: AnalyzedWorkspace, where: Location | None) -> ast.Call | None:
    """The call whose function is the expression at `where`, such as the `exec` of `exec(code)`."""
    if where is None:
        return None
    file = context.file(where.file)
    for node in ast.walk(file.tree):
        if isinstance(node, ast.Call) and file.location_of_node(node.func) == where:
            return node
    return None


def _first_argument(call: ast.Call, keyword_name: str) -> ast.expr | None:
    if call.args and not isinstance(call.args[0], ast.Starred):
        return call.args[0]
    return next((keyword.value for keyword in call.keywords if keyword.arg == keyword_name), None)


def _runs_only_code_that_cannot_reach(call: ast.Call, name: str) -> bool:
    """True when `eval`, `exec`, or `compile` is given code written as a literal that cannot reach the name.

    Such code reaches a global of another module only by spelling its name, by importing, or through reflection, and
    the local of a function only by spelling its name or through reflection; code that may do any of those counts.
    Names computed at run time and given to `getattr` are not seen (see docs/limitations.md).
    """
    code = _first_argument(call, "source")
    if code is None or not isinstance(code, ast.Constant) or not isinstance(code.value, (str, bytes)):
        return False
    try:
        tree = ast.parse(code.value)
    except (SyntaxError, ValueError):
        return True
    spelling = re.compile(rf"\b{re.escape(name)}\b")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return False
        if any(
            identifier == name or identifier in _SPELLINGS_THAT_REACH_NAMES_BY_TEXT for identifier in _identifiers_of(node)
        ):
            return False
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if spelling.search(text):
                return False
    return True


def _identifiers_of(node: ast.AST) -> list[str]:
    """The names that the node itself spells, such as the `id` of a Name or the `names` of a `global` statement."""
    if isinstance(node, ast.Constant):
        return []
    identifiers: list[str] = []
    for _, value in ast.iter_fields(node):
        if isinstance(value, str):
            identifiers.append(value)
        elif isinstance(value, list):
            identifiers.extend(item for item in value if isinstance(item, str))
    return identifiers


_SPELLINGS_THAT_REACH_NAMES_BY_TEXT = frozenset(
    """
    eval exec compile breakpoint __import__ import_module globals locals vars dir getattr setattr delattr hasattr
    __getattribute__ __getattr__ __setattr__ __delattr__ attrgetter methodcaller modules __dict__ __globals__
    __builtins__ builtins f_globals f_locals f_back _getframe currentframe getmembers __subclasses__
    """.split()
)


def _module_object_by_name_can_reach(
    context: AnalyzedWorkspace, access: DynamicAccess, call: ast.Call | None, file: SourceFile, symbol: Symbol
) -> bool:
    """`importlib.import_module`, `__import__`, and `sys.modules` give a module object from a string.

    A literal module name reaches only that module (and its submodules, through attributes).
    From any module object, a global is reached only by spelling its name, as an attribute or a string, or by
    reading the module's namespace as a whole (see docs/limitations.md for names computed at run time).
    """
    if not symbol.is_module_global:
        return False
    if access is DynamicAccess.IMPORT_MODULE and call is not None:
        module_name = _first_argument(call, "name")
        is_absolute_literal = (
            isinstance(module_name, ast.Constant)
            and isinstance(module_name.value, str)
            and not module_name.value.startswith(".")
            and not any(keyword.arg == "package" for keyword in call.keywords)
            and len(call.args) < 2
        )
        if is_absolute_literal:
            reached = module_name.value
            for candidate in (file.module_name, "__main__"):
                if candidate is not None and (candidate == reached or candidate.startswith(f"{reached}.")):
                    break
            else:
                return False
    if next(find_uses_of_the_spelling_outside_the_binding_model(context, symbol.name), None) is not None:
        return True
    return _some_module_namespace_may_be_read_whole(context)


def _some_module_namespace_may_be_read_whole(context: AnalyzedWorkspace) -> bool:
    """`m.__dict__`, `vars(m)`, `dir(m)`, `inspect.getmembers(m)`, and the like, for any expression `m`."""
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Attribute) and node.attr in _ATTRIBUTES_LISTING_A_NAMESPACE:
                return True
            if isinstance(node, ast.Name) and node.id in _FUNCTIONS_LISTING_A_NAMESPACE:
                return True
            if isinstance(node, ast.Attribute) and node.attr in _FUNCTIONS_LISTING_A_NAMESPACE:
                return True
    return False


_ATTRIBUTES_LISTING_A_NAMESPACE = frozenset({"__dict__", "__globals__", "f_globals"})
_FUNCTIONS_LISTING_A_NAMESPACE = frozenset({"vars", "dir", "getmembers", "getmembers_static"})


def _has_string_mentioning(annotation: ast.AST, name: str) -> bool:
    word = re.compile(rf"\b{re.escape(name)}\b")
    return any(
        isinstance(node, ast.Constant) and isinstance(node.value, str) and word.search(node.value)
        for node in ast.walk(annotation)
    )


def _module_imported_from(file: SourceFile, statement: ast.ImportFrom) -> str:
    if statement.level == 0:
        return statement.module or ""
    base = file.containing_package_name
    for _ in range(statement.level - 1):
        base = base.rpartition(".")[0]
    return ".".join(part for part in (base, statement.module) if part)


def _may_be_imported_by_another_file(workspace: Workspace, file: SourceFile) -> bool:
    return next(_imports_that_may_be_of(workspace, file), None) is not None


def _imports_that_may_be_of(workspace: Workspace, file: SourceFile) -> Iterator[tuple[SourceFile, ImportStatement]]:
    """Every import statement that may import the file's module, including `import __main__`."""
    names_of_file = _names_the_file_may_be_imported_as(file) | {"__main__"}
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = _module_imported_from(other, node)
                names = [base, *(f"{base}.{alias.name}" for alias in node.names)]
            if names_of_file.intersection(names):
                yield other, node


def _names_the_file_may_be_imported_as(file: SourceFile) -> set[str]:
    """Its module name, and each shorter name it has when a directory above it is an import root, as pytest makes
    the directory of a test file: tests/helpers.py may be imported as `helpers` as well as `tests.helpers`."""
    parts = file.path[: -len(".py")].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    names = set()
    for start in range(len(parts) - 1, -1, -1):
        if not parts[start].isidentifier():
            break
        names.add(".".join(parts[start:]))
    return names


def _check_not_importing_is_unobservable(
    context: AnalyzedWorkspace, file: SourceFile, statement: ImportStatement, alias: ast.alias
) -> None:
    """Removing the alias must not skip running a module, binding a submodule, or raising ImportError."""
    workspace = context.workspace
    earlier = file.tree.body[: file.tree.body.index(statement)]
    if isinstance(statement, ast.Import):
        if _is_loaded_earlier(file, earlier, alias.name):
            return
        if "." not in alias.name and _is_standard_module_without_effects(workspace, alias.name):
            return
        raise _effects(f"importing {alias.name} may be the first time it runs, which may do something")
    module = _module_imported_from(file, statement)
    if _is_imported_member_earlier(file, earlier, module, alias.name):
        return
    module_stays_loaded = len(statement.names) > 1 or _is_loaded_earlier(file, earlier, module)
    if module in workspace.modules:
        if not module_stays_loaded:
            raise _effects(f"importing {module} may be the first time it runs, which may do something")
        if f"{module}.{alias.name}" in workspace.modules:
            raise _effects(f"{alias.name} is a submodule, which may run only because of this import")
        if not _is_always_defined_by(workspace.modules[module], alias.name):
            raise _effects(f"{module} may not define {alias.name}, so the import may raise ImportError")
        return
    if not _is_standard_module_without_effects(workspace, module):
        raise _effects(f"{module} is not a module that is known to be importable without effects")
    if module in _PLATFORM_DEPENDENT_MODULES:
        raise _effects(f"whether {module} has {alias.name} can depend on the platform")
    imported = importlib.import_module(module)
    if not hasattr(imported, alias.name):
        raise _effects(f"{module} may not define {alias.name}, so the import may raise ImportError")
    if isinstance(getattr(imported, alias.name), ModuleType):
        if f"{module}.{alias.name}" not in _STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS:
            raise _effects(f"{alias.name} is a module that may run only because of this import")
        _check_no_attribute_relies_on_the_submodule(workspace, alias.name)
    if "." in module and not module_stays_loaded:
        _check_no_attribute_relies_on_the_submodule(workspace, module.rpartition(".")[2])


def _effects(why: str) -> RefusalError:
    return RefusalError(RemoveUnusedImportCodes.IMPORT_MAY_HAVE_EFFECTS, f"Removing the import is not safe: {why}.")


def _check_no_attribute_relies_on_the_submodule(workspace: Workspace, submodule_name: str) -> None:
    """`import a` followed by `a.b` works only if something imported `a.b`."""
    for file in workspace.files.values():
        if any(isinstance(node, ast.Attribute) and node.attr == submodule_name for node in ast.walk(file.tree)):
            raise _effects(f"{file.path} reads .{submodule_name}, which may need this import to have run")


def _is_loaded_earlier(file: SourceFile, earlier_statements: list[ast.stmt], module: str) -> bool:
    for statement in earlier_statements:
        loaded: list[str] = []
        if isinstance(statement, ast.Import):
            loaded = [alias.name for alias in statement.names]
        elif isinstance(statement, ast.ImportFrom):
            loaded = [_module_imported_from(file, statement)]
        if any(name == module or name.startswith(f"{module}.") for name in loaded):
            return True
    return False


def _is_imported_member_earlier(
    file: SourceFile, earlier_statements: list[ast.stmt], module: str, member_name: str
) -> bool:
    return any(
        isinstance(statement, ast.ImportFrom)
        and _module_imported_from(file, statement) == module
        and any(alias.name == member_name for alias in statement.names)
        for statement in earlier_statements
    )


def _is_standard_module_without_effects(workspace: Workspace, module: str) -> bool:
    top = module.partition(".")[0]
    is_shadowed = any(
        path == f"{top}.py" or path.endswith(f"/{top}.py") or path.endswith(f"{top}/__init__.py") for path in workspace.files
    )
    return module in _STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS and top in sys.stdlib_module_names and not is_shadowed


def _is_always_defined_by(module_file: SourceFile, name: str) -> bool:
    """True when a statement directly in the module binds the name, and nothing deletes it."""
    if any(isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Del) for node in ast.walk(module_file.tree)):
        return False
    for statement in module_file.tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and statement.name == name:
            return True
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in statement.targets
        ):
            return True
        if isinstance(statement, (ast.Import, ast.ImportFrom)) and any(
            (alias.asname or alias.name) == name for alias in statement.names
        ):
            return True
    return False


def _edit_removing_alias(workspace: Workspace, file: SourceFile, statement: ImportStatement, alias: ast.alias) -> TextEdit:
    def layout(why: str) -> RefusalError:
        return RefusalError(RemoveUnusedImportCodes.IMPORT_LAYOUT_NOT_SUPPORTED, why, file.location_of_node(statement))

    if len(statement.names) == 1:
        start, end = lines_of_statement(file, statement)
        if not statement_fills_its_lines(file, statement) or "#" in file.text[start:end]:
            raise layout("The import shares its lines with other code or a comment.")
        following = file.tree.body[1:2]
        if file.tree.body[0] is statement and following and _is_string_statement(following[0]):
            raise layout("Without the import, the string after it would be a docstring.")
        return workspace.edit(file.path, start, end, "")
    index = statement.names.index(alias)
    if index + 1 < len(statement.names):
        start, end = file.start_offset(alias), file.start_offset(statement.names[index + 1])
    else:
        start, end = file.end_offset(statement.names[index - 1]), file.end_offset(alias)
    if "#" in file.text[start:end] or "\\" in file.text[start:end]:
        raise layout("Removing the name would remove a comment or a line continuation.")
    return workspace.edit(file.path, start, end, "")


def _is_string_statement(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _verify_only_the_alias_is_gone(old: SourceFile, new: SourceFile, statement: ImportStatement, alias: ast.alias) -> None:
    expected = copy.deepcopy(old.tree)
    index = old.tree.body.index(statement)
    if len(statement.names) == 1:
        del expected.body[index]
    else:
        del expected.body[index].names[statement.names.index(alias)]
    if ast.dump(expected) != ast.dump(new.tree):
        raise RefusalError(RefusalCodes.INTERNAL_VERIFICATION_FAILED, "More than the import changed.")


def _add_remove_unused_import_options(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="PATH",
        help="a file or directory of separate programs that the import cannot affect, such as test fixtures; "
        "refused if one imports a workspace module (repeatable)",
    )


DESCRIPTOR = RefactoringDescriptor(
    name="remove-unused-import",
    help="delete an import of a name that nothing uses",
    location_kind=AtCursor(),
    request_class=RemoveUnusedImportRequest,
    run=remove_unused_import,
    request_from_options=lambda location, options: RemoveUnusedImportRequest(
        location.file, location.start, location.selection_pattern, excluded_paths_from_options(options)
    ),
    add_command_line_options=_add_remove_unused_import_options,
    request_from_command_line=lambda location, arguments: RemoveUnusedImportRequest(
        location.file, location.start, location.selection_pattern, tuple(arguments.exclude)
    ),
)
