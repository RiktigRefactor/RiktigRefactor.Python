"""Remove Unused Import: deletes an import of a name that nothing uses, when not importing it cannot be observed.

See docs/remove-unused-import.md.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from types import ModuleType
from typing import Union

from riktigrefactor import syntax_trees
from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    is_workspace_class_name,
    module_object_by_name_may_reach,
    uses_of_sys_modules,
)
from riktigrefactor.matching_nodes import MatchingNodes
from riktigrefactor.members_with_a_role import Role, role_of_global
from riktigrefactor.module_import_effects import (
    PLATFORM_DEPENDENT_MODULES,
    STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS,
    from_import_calls_getattr_of,
    is_always_defined_by,
    is_listed_standard_module,
    is_standard_module_without_effects,
    module_imported_from,
    names_the_file_may_be_imported_as,
    type_checking_may_be_set,
    why_first_import_may_have_effects,
    why_standard_module_may_have_effects,
)
from riktigrefactor.names_in_strings import find_access_by_spelling
from riktigrefactor.names_of_test_frameworks import (
    FRAMEWORK_MAY_USE_WARNING,
    why_pytest_may_use_an_import,
)
from riktigrefactor.protocol import (
    DynamicAccess,
    Location,
    RefactoringWarning,
    RefusalCodes,
    RefusalError,
    RemoveUnusedImportRequest,
    Result,
    Success,
    TextEdit,
    excluded_paths_from_options,
    experimental_refactoring,
)
from riktigrefactor.refactoring_descriptor import AtCursor, RefactoringDescriptor
from riktigrefactor.selection_pattern import check_selection_pattern
from riktigrefactor.semantics import (
    OccurrenceRole,
    Symbol,
    SymbolKind,
    analyze_workspace,
)
from riktigrefactor.source_statements import (
    lines_of_statement,
    parent_map,
    statement_fills_its_lines,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.suspect_calls import stored_suspect_that_it_may_call, uses_at
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.verification import verify_edits
from riktigrefactor.visible_outside import warnings_about
from riktigrefactor.workspace import SourceFile, Workspace


class RemoveUnusedImportCodes:
    """The refusal codes of Remove Unused Import (see refusal-codes.md)."""

    NOT_A_MODULE_LEVEL_IMPORT = "not-a-module-level-import"
    IMPORT_IS_USED = "import-is-used"
    IMPORT_MAY_HAVE_EFFECTS = "import-may-have-effects"
    IMPORT_LAYOUT_NOT_SUPPORTED = "import-layout-not-supported"
    DYNAMIC_ACCESS_POSSIBLE = "dynamic-access-possible"
    EXCLUDED_FILE_IMPORTS_WORKSPACE = "excluded-file-imports-workspace"


ImportStatement = Union[ast.Import, ast.ImportFrom]
_FUNCTIONS_FINDING_AN_ATTRIBUTE = SuspectPaths(
    "builtins.delattr",
    "builtins.getattr",
    "builtins.hasattr",
    "operator.attrgetter",
    "unittest.mock.patch.object",
    "*.attrgetter",
    "*.delattr",
    "*.object",
    "*.setattr",
)


@experimental_refactoring
def remove_unused_import(
    request: RemoveUnusedImportRequest, workspace: Workspace
) -> Result:
    check_selection_pattern(request, workspace)
    workspace = _without_excluded_files(
        workspace, workspace.file(request.file).path, request.excluded_paths
    )
    file = workspace.file(request.file)
    context = AnalyzedWorkspace(workspace, analyze_workspace(workspace))
    found = _import_at(context, file, file.offset_of_position(request.position))
    _check_nothing_uses_the_name(context, file, found)
    if found.placement is not _Placement.TYPE_CHECKING_BLOCK:
        _check_unittest_does_not_use_the_name(context, file, found.symbol)
        _check_no_dynamic_access_can_reach(context, file, found.symbol)
        _check_not_importing_is_unobservable(context, file, found)
    edit, removes_the_block = _edit_removing_alias(workspace, file, found)
    new_workspace = verify_edits(workspace, (edit,), edited_regions_are_rewritten=True)
    _verify_only_the_alias_is_gone(
        file, new_workspace.file(file.path), found, removes_the_block
    )
    warnings: tuple[RefactoringWarning, ...] = ()
    if found.placement is _Placement.MODULE:
        warnings = (
            *warnings_about(context, found.symbol, "would not find it"),
            *_warnings_about_pytest(context, file, found),
        )
    return Success(workspace.root_text, (edit,), warnings)


def _warnings_about_pytest(
    context: AnalyzedWorkspace, file: SourceFile, found: _FoundImport
) -> list[RefactoringWarning]:
    role = why_pytest_may_use_an_import(context, found.symbol)
    if role is None:
        return []
    return [
        RefactoringWarning(
            FRAMEWORK_MAY_USE_WARNING,
            f"pytest will no longer find {found.symbol.name} in {file.path} by its name, {role}.",
            file.location_of_node(found.statement),
        )
    ]


class _Placement(Enum):
    MODULE = "directly in the module"
    TYPE_CHECKING_BLOCK = "in the body of `if TYPE_CHECKING:` directly in the module"
    FUNCTION = "in a function"


@dataclass(frozen=True)
class _FoundImport:
    statement: ImportStatement
    alias: ast.alias
    symbol: Symbol
    placement: _Placement
    block: list[ast.stmt]
    """The statements that hold the import statement, such as the body of a function or of an `if`."""
    block_owner: ast.AST
    """The node whose block it is: the module, the `if TYPE_CHECKING:`, or a statement in a function."""
    function: ast.FunctionDef | ast.AsyncFunctionDef | None
    module_statement: ast.stmt
    """The statement directly in the module that holds the import statement, or is it."""


def _without_excluded_files(
    workspace: Workspace, target_path: str, excluded_paths: tuple[str, ...]
) -> Workspace:
    """The caller asserts that the excluded files are separate programs, which this import cannot affect.

    An excluded file that imports a workspace module would be part of the same program, so it is refused.
    """
    if not excluded_paths:
        return workspace
    prefixes = [
        workspace.relative_path(path.replace("\\", "/")).rstrip("/")
        for path in excluded_paths
    ]

    def is_excluded(path: str) -> bool:
        return any(
            prefix in ("", ".") or path == prefix or path.startswith(f"{prefix}/")
            for prefix in prefixes
        )

    if is_excluded(target_path):
        raise RefusalError(
            RefusalCodes.INVALID_SELECTION,
            f"{target_path} is one of the excluded files.",
        )
    kept = workspace.with_files(
        file for path, file in workspace.files.items() if not is_excluded(path)
    )
    for path, file in workspace.files.items():
        if is_excluded(path):
            _check_imports_no_workspace_module(kept, file)
    return kept


def _check_imports_no_workspace_module(
    workspace: Workspace, excluded_file: SourceFile
) -> None:
    for node in ast.walk(excluded_file.tree):
        imported: list[str] = []
        if isinstance(node, ast.Import):
            imported = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = module_imported_from(excluded_file, node)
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
    prefixes = {".".join(parts[:count]) for count in range(1, len(parts) + 1)}
    return any(
        module in prefixes or module.startswith(f"{name}.")
        for module in workspace.modules
    )


def _import_at(
    context: AnalyzedWorkspace, file: SourceFile, offset: int
) -> _FoundImport:
    def not_supported(why: str) -> RefusalError:
        return RefusalError(
            RemoveUnusedImportCodes.NOT_A_MODULE_LEVEL_IMPORT,
            f"{why}; imports directly in the module, in `if TYPE_CHECKING:` directly in the module, and in functions "
            "are supported.",
        )

    parents = parent_map(file.tree)
    for occurrence in context.bindings.occurrences_at_cursor(file.path, offset):
        if (
            not isinstance(occurrence.node, ast.alias)
            or occurrence.role is not OccurrenceRole.IMPORT_BINDING
        ):
            continue
        statement = parents[id(occurrence.node)]
        if not isinstance(statement, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(statement, ast.ImportFrom) and statement.module == "__future__":
            raise not_supported(
                "A `from __future__` import changes how the module compiles"
            )
        block_owner = parents[id(statement)]
        block = next(
            value
            for _, value in ast.iter_fields(block_owner)
            if isinstance(value, list) and statement in value
        )
        module_statement: ast.AST = statement
        while parents[id(module_statement)] is not file.tree:
            module_statement = parents[id(module_statement)]
        assert isinstance(module_statement, ast.stmt)
        scope_node = _innermost_scope(parents, statement)
        function: ast.FunctionDef | ast.AsyncFunctionDef | None = None
        if block_owner is file.tree:
            placement = _Placement.MODULE
        elif (
            block_owner is module_statement
            and isinstance(block_owner, ast.If)
            and block is block_owner.body
            and _is_type_checking(context, file, block_owner.test)
        ):
            placement = _Placement.TYPE_CHECKING_BLOCK
        elif isinstance(scope_node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            placement = _Placement.FUNCTION
            function = scope_node
        else:
            raise not_supported(
                "The import is in a block that may not run, or in a class body"
            )
        return _FoundImport(
            statement,
            occurrence.node,
            occurrence.symbol,
            placement,
            block,
            block_owner,
            function,
            module_statement,
        )
    raise not_supported("The cursor is not on a name that an import statement binds")


def _innermost_scope(parents: dict[int, ast.AST], node: ast.AST) -> ast.AST:
    """The function, class, or module whose body holds the node."""
    while True:
        node = parents[id(node)]
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)
        ):
            return node


def _is_type_checking(
    context: AnalyzedWorkspace, file: SourceFile, test: ast.expr
) -> bool:
    """`TYPE_CHECKING` or `typing.TYPE_CHECKING`, from the `typing` module, when nothing can set it to true."""
    if type_checking_may_be_set(context.workspace):
        return False
    module = context.bindings.module_of_file(file.path)
    if isinstance(test, ast.Name):
        origins = [
            context.bindings.origin_of(occurrence.symbol)
            for occurrence in module.occurrences_of_node(test)
        ]
        return bool(origins) and all(
            origin.kind is SymbolKind.EXTERNAL
            and origin.module == "typing"
            and origin.name == "TYPE_CHECKING"
            for origin in origins
        )
    if (
        isinstance(test, ast.Attribute)
        and test.attr == "TYPE_CHECKING"
        and isinstance(test.value, ast.Name)
    ):
        origins = [
            context.bindings.origin_of(occurrence.symbol)
            for occurrence in module.occurrences_of_node(test.value)
        ]
        return bool(origins) and all(
            origin.kind is SymbolKind.EXTERNAL
            and origin.module == "typing"
            and origin.name == ""
            for origin in origins
        )
    return False


def _check_nothing_uses_the_name(
    context: AnalyzedWorkspace, file: SourceFile, found: _FoundImport
) -> None:
    symbol = found.symbol

    def used(why: str) -> RefusalError:
        return RefusalError(
            RemoveUnusedImportCodes.IMPORT_IS_USED, f"{symbol.name} may be used: {why}."
        )

    if file.is_package_initializer and symbol.is_module_global:
        raise used(
            "a package's __init__.py makes its imports available to the package's users"
        )
    if len(context.bindings.occurrences_of(symbol)) != 1:
        raise used("the module uses or binds the name elsewhere")
    for occurrence in context.bindings.occurrences:
        if occurrence.file != file.path and context.bindings.may_use(
            occurrence, symbol
        ):
            raise used(f"{occurrence.file} uses it through this module")
    code_that_may_spell_it: ast.AST = file.tree
    if not symbol.is_module_global and found.function is not None:
        code_that_may_spell_it = found.function
    for node in ast.walk(code_that_may_spell_it):
        if isinstance(node, ast.Name) and node.id == symbol.name:
            raise used("it is written in the module, such as in an annotation")
        if isinstance(node, ast.Constant) and node.value == symbol.name:
            raise used("a string of the module spells it, as __all__ would")
        annotation = getattr(node, "annotation", None) or getattr(node, "returns", None)
        if annotation is not None and _has_string_mentioning(annotation, symbol.name):
            raise used("a string annotation mentions it")
    if not symbol.is_module_global:
        return
    for other, node in _imports_that_may_be_of(context.workspace, file):
        if isinstance(node, ast.ImportFrom) and any(
            alias.name in (symbol.name, "*") for alias in node.names
        ):
            raise used(f"{other.path} may import it from this module")
    if _may_be_imported_by_another_file(context.workspace, file):
        for other in context.workspace.files.values():
            if any(
                isinstance(node, ast.Attribute) and node.attr == symbol.name
                for node in ast.walk(other.tree)
            ):
                raise used(
                    f"{other.path} reads an attribute with that name, perhaps from this module"
                )


def _check_unittest_does_not_use_the_name(
    context: AnalyzedWorkspace, file: SourceFile, symbol: Symbol
) -> None:
    """unittest runs a test, and a hook, that a module only imports."""
    if not symbol.is_module_global:
        return
    role = role_of_global(context, file, symbol.name)
    if role is None and _may_be_an_imported_test_case(context, symbol):
        role = Role(
            "it may be a class based on unittest.TestCase, which unittest finds in a module"
        )
    if role is not None:
        raise RefusalError(
            RemoveUnusedImportCodes.IMPORT_IS_USED,
            f"{symbol.name} may be used: {role.why}.",
            role.location,
        )


def _may_be_an_imported_test_case(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    """Whether the name may be a class with a base from unittest, or from outside the workspace, where tests may run."""
    runs_tests = any(
        "unittest" in file.text for file in context.workspace.files.values()
    )
    pending, seen = list(context.bindings.possible_origins_of(symbol)), set()
    while runs_tests and pending:
        origin = pending.pop()
        if origin in seen:
            continue
        seen.add(origin)
        if origin.kind is SymbolKind.EXTERNAL:
            top = origin.module.partition(".")[0]
            if top == "unittest" or top not in STANDARD_LIBRARY_MODULES:
                return True
        for binding in context.bindings.binding_occurrences_of(origin):
            if not isinstance(binding.node, ast.ClassDef):
                continue
            file = context.file(binding.file)
            for base in binding.node.bases:
                possible = context.bindings.meanings.of_expression(file, base).possible
                if not possible:
                    return True
                pending.extend(possible)
    return False


def _check_no_dynamic_access_can_reach(
    context: AnalyzedWorkspace, file: SourceFile, symbol: Symbol
) -> None:
    for access, description, where in find_access_by_spelling(context, [symbol]):
        call = _call_of_function_at(context, where)
        if (
            access is DynamicAccess.EVAL
            and call is not None
            and _runs_only_code_that_cannot_reach(call, symbol.name)
        ):
            continue
        if access in (
            DynamicAccess.IMPORT_MODULE,
            DynamicAccess.SYS_MODULES,
        ) and not _module_object_by_name_can_reach(context, access, call, file, symbol):
            continue
        raise RefusalError(
            RemoveUnusedImportCodes.DYNAMIC_ACCESS_POSSIBLE,
            f"{description} may use {symbol.name} by its spelling.",
            where,
        )


def _call_of_function_at(
    context: AnalyzedWorkspace, where: Location | None
) -> ast.Call | None:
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
    return next(
        (keyword.value for keyword in call.keywords if keyword.arg == keyword_name),
        None,
    )


def _is_call_of_import_module(call: ast.Call) -> bool:
    """Not `__import__`, which returns the top package of a dotted name, so every module under it is reachable."""
    function = call.func
    if isinstance(function, ast.Attribute):
        return function.attr == "import_module"
    return isinstance(function, ast.Name) and function.id == "import_module"


def _runs_only_code_that_cannot_reach(call: ast.Call, name: str) -> bool:
    """True when `eval`, `exec`, or `compile` is given code written as a literal that cannot reach the name.

    Such code reaches a global of another module only by spelling its name, by importing, or through reflection, and
    the local of a function only by spelling its name or through reflection; code that may do any of those counts.
    Names computed at run time and given to `getattr` are not seen (see docs/limitations.md).
    """
    code = _first_argument(call, "source")
    if (
        code is None
        or not isinstance(code, ast.Constant)
        or not isinstance(code.value, (str, bytes))
    ):
        return False
    try:
        tree = syntax_trees.parse(code.value)
    except (SyntaxError, ValueError):
        return True
    spelling = re.compile(rf"\b{re.escape(name)}\b")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return False
        if any(
            identifier == name or identifier in _SPELLINGS_THAT_REACH_NAMES_BY_TEXT
            for identifier in _identifiers_of(node)
        ):
            return False
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            text = (
                node.value
                if isinstance(node.value, str)
                else node.value.decode("latin-1")
            )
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
    [
        "eval",
        "exec",
        "compile",
        "breakpoint",
        "__import__",
        "import_module",
        "globals",
        "locals",
        "vars",
        "dir",
        "getattr",
        "setattr",
        "delattr",
        "hasattr",
        "__getattribute__",
        "__getattr__",
        "__setattr__",
        "__delattr__",
        "attrgetter",
        "methodcaller",
        "modules",
        "__dict__",
        "__globals__",
        "__builtins__",
        "builtins",
        "f_globals",
        "f_locals",
        "f_back",
        "_getframe",
        "currentframe",
        "getmembers",
        "__subclasses__",
    ]
)


def _module_object_by_name_can_reach(
    context: AnalyzedWorkspace,
    access: DynamicAccess,
    call: ast.Call | None,
    file: SourceFile,
    symbol: Symbol,
) -> bool:
    """`importlib.import_module`, `__import__`, and `sys.modules` give a module object from a string.

    A literal module name reaches only that module (and its submodules, through attributes).
    From any module object, a global is reached as module_object_by_name_may_reach describes.
    """
    if not symbol.is_module_global:
        return False
    if (
        access is DynamicAccess.IMPORT_MODULE
        and call is not None
        and _is_call_of_import_module(call)
    ):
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
                if candidate is not None and (
                    candidate == reached or candidate.startswith(f"{reached}.")
                ):
                    break
            else:
                return False
    return module_object_by_name_may_reach(context, symbol.name)


def _has_string_mentioning(annotation: ast.AST, name: str) -> bool:
    word = re.compile(rf"\b{re.escape(name)}\b")
    return any(
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and word.search(node.value)
        for node in ast.walk(annotation)
    )


def _may_be_imported_by_another_file(workspace: Workspace, file: SourceFile) -> bool:
    return next(_imports_that_may_be_of(workspace, file), None) is not None


def _imports_that_may_be_of(
    workspace: Workspace, file: SourceFile
) -> Iterator[tuple[SourceFile, ImportStatement]]:
    """Every import statement that may import the file's module, including `import __main__`."""
    names_of_file = names_the_file_may_be_imported_as(file) | {"__main__"}
    for other in workspace.files.values():
        for node in ast.walk(other.tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = module_imported_from(other, node)
                names = [base, *(f"{base}.{alias.name}" for alias in node.names)]
            else:
                continue
            if names_of_file.intersection(names):
                yield other, node


def _check_not_importing_is_unobservable(
    context: AnalyzedWorkspace, file: SourceFile, found: _FoundImport
) -> None:
    """Removing the alias must not skip running a module, binding a submodule, or raising ImportError.

    In a function, the statements directly in the module before the one that defines it have run, and so have the
    statements before the import in its own block.
    """
    workspace = context.workspace
    statement, alias = found.statement, found.alias
    earlier = file.tree.body[: file.tree.body.index(found.module_statement)]
    if found.block is not file.tree.body:
        earlier += found.block[: found.block.index(statement)]
    if isinstance(statement, ast.Import):
        if _is_loaded_earlier(file, earlier, alias.name):
            _check_sys_modules_cannot_unload(context, alias.name)
            return
        if "." not in alias.name and is_standard_module_without_effects(
            workspace, alias.name
        ):
            return
        _check_first_import_has_no_effects(context, file, alias.name)
        return
    module = module_imported_from(file, statement)
    if (
        module in workspace.modules
        and len(statement.names) == 1
        and from_import_calls_getattr_of(workspace.modules[module])
    ):
        raise _effects(f"{module} defines __getattr__, which a from-import calls")
    if _is_imported_member_earlier(file, earlier, module, alias.name):
        _check_sys_modules_cannot_unload(context, module)
        return
    module_stays_loaded = len(statement.names) > 1 or _is_loaded_earlier(
        file, earlier, module
    )
    if len(statement.names) == 1 and module_stays_loaded:
        _check_sys_modules_cannot_unload(context, module)
    if module in workspace.modules:
        if not module_stays_loaded:
            _check_first_import_has_no_effects(context, file, module)
        if f"{module}.{alias.name}" in workspace.modules:
            raise _effects(
                f"{alias.name} is a submodule, which may run only because of this import"
            )
        if not is_always_defined_by(workspace.modules[module], alias.name):
            raise _effects(
                f"{module} may not define {alias.name}, so the import may raise ImportError"
            )
        return
    if not (
        is_listed_standard_module(workspace, module)
        if module_stays_loaded
        else is_standard_module_without_effects(workspace, module)
    ):
        raise _effects(why_standard_module_may_have_effects(workspace, module))
    if module in PLATFORM_DEPENDENT_MODULES:
        raise _effects(f"whether {module} has {alias.name} can depend on the platform")
    imported = importlib.import_module(module)
    if not hasattr(imported, alias.name):
        raise _effects(
            f"{module} may not define {alias.name}, so the import may raise ImportError"
        )
    if isinstance(getattr(imported, alias.name), ModuleType):
        if f"{module}.{alias.name}" not in STANDARD_MODULES_WITHOUT_IMPORT_EFFECTS:
            raise _effects(
                f"{alias.name} is a module that may run only because of this import"
            )
        _check_no_attribute_relies_on_the_submodule(context, alias.name)
    if "." in module and not module_stays_loaded:
        _check_no_attribute_relies_on_the_submodule(context, module.rpartition(".")[2])


def _check_sys_modules_cannot_unload(context: AnalyzedWorkspace, module: str) -> None:
    """An earlier import has loaded the module, but if it is removed from `sys.modules`, this import runs it again."""
    if is_standard_module_without_effects(context.workspace, module):
        return
    for use in uses_of_sys_modules(context):
        raise _effects(
            f"{use.file.path} uses sys.modules, which can unload {module} so that this import runs it again"
        )


def _check_first_import_has_no_effects(
    context: AnalyzedWorkspace, file: SourceFile, module: str
) -> None:
    first_time = f"importing {module} may be the first time it runs"
    if module not in context.workspace.modules:
        why = why_standard_module_may_have_effects(context.workspace, module)
        raise _effects(f"{first_time}, and {why}")
    reason = why_first_import_may_have_effects(context.workspace, module, file)
    if reason is not None:
        raise _effects(f"{first_time}, and {reason}")
    for use in uses_of_sys_modules(context):
        raise _effects(
            f"{first_time}, and {use.file.path} reads sys.modules, which lists the modules that have run"
        )
    for submodule_name in module.split(".")[1:]:
        _check_no_attribute_relies_on_the_submodule(context, submodule_name)


def _effects(why: str) -> RefusalError:
    return RefusalError(
        RemoveUnusedImportCodes.IMPORT_MAY_HAVE_EFFECTS,
        f"Removing the import is not safe: {why}.",
    )


def _check_no_attribute_relies_on_the_submodule(
    context: AnalyzedWorkspace, submodule_name: str
) -> None:
    """`import a` followed by `a.b` or `hasattr(a, "b")` works only if something imported `a.b`, and so does the name `b`
    in `a/__init__.py`.
    """
    readers = [
        file.path
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
        if (isinstance(node, ast.Attribute) and node.attr == submodule_name)
        or (
            isinstance(node, ast.Call)
            and _may_look_for_it_in_a_module(context, file, node, submodule_name)
        )
    ]
    readers += [
        occurrence.file
        for occurrence in context.bindings.occurrences
        if occurrence.role is OccurrenceRole.READ
        and occurrence.source_name == submodule_name
        and occurrence.symbol.kind is SymbolKind.MODULE
    ]
    if readers:
        raise _effects(
            f"{readers[0]} reads {submodule_name} of a package, which may need this import to have run"
        )


def _may_look_for_it_in_a_module(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call, name: str
) -> bool:
    """`hasattr(package, "name")`, `attrgetter("name")`, and the like."""
    given = [*call.args, *(keyword.value for keyword in call.keywords)]
    if not any(
        isinstance(argument, ast.Constant)
        and isinstance(argument.value, str)
        and name in argument.value.split(".")
        for argument in given
    ):
        return False
    module = context.bindings.module_of_file(file.path)
    suspects = _FUNCTIONS_FINDING_AN_ATTRIBUTE
    return not is_workspace_class_name(context, module, given[0]) and (
        bool(uses_at(context, call.func, suspects))
        or stored_suspect_that_it_may_call(context, file, call, suspects) is not None
    )


def _is_loaded_earlier(
    file: SourceFile, earlier_statements: list[ast.stmt], module: str
) -> bool:
    for statement in earlier_statements:
        loaded: list[str] = []
        if isinstance(statement, ast.Import):
            loaded = [alias.name for alias in statement.names]
        elif isinstance(statement, ast.ImportFrom):
            loaded = [module_imported_from(file, statement)]
        if any(name == module or name.startswith(f"{module}.") for name in loaded):
            return True
    return False


def _is_imported_member_earlier(
    file: SourceFile, earlier_statements: list[ast.stmt], module: str, member_name: str
) -> bool:
    return any(
        isinstance(statement, ast.ImportFrom)
        and module_imported_from(file, statement) == module
        and any(alias.name == member_name for alias in statement.names)
        for statement in earlier_statements
    )


def _edit_removing_alias(
    workspace: Workspace, file: SourceFile, found: _FoundImport
) -> tuple[TextEdit, bool]:
    """The edit, and whether it removes the whole `if TYPE_CHECKING:` that held only the import."""
    statement, alias = found.statement, found.alias

    def layout(why: str) -> RefusalError:
        return RefusalError(
            RemoveUnusedImportCodes.IMPORT_LAYOUT_NOT_SUPPORTED,
            why,
            file.location_of_node(statement),
        )

    if len(statement.names) == 1:
        removed: ast.stmt = statement
        block = found.block
        removes_the_block = len(block) == 1
        if removes_the_block:
            if (
                found.placement is not _Placement.TYPE_CHECKING_BLOCK
                or found.module_statement.orelse
            ):
                raise layout("Without the import, its block would be empty.")
            removed, block = found.module_statement, file.tree.body
        start, end = lines_of_statement(file, removed)
        if not statement_fills_its_lines(file, removed):
            raise layout("The import shares its lines with other code.")
        block_may_have_a_docstring = block is file.tree.body or (
            found.function is not None and block is found.function.body
        )
        following = block[1:2]
        if (
            block_may_have_a_docstring
            and block[0] is removed
            and following
            and _is_string_statement(following[0])
        ):
            raise layout(
                "Without the import, the string after it would be a docstring."
            )
        return workspace.edit(file.path, start, end, ""), removes_the_block
    index = statement.names.index(alias)
    if index + 1 < len(statement.names):
        start, end = (
            file.start_offset(alias),
            file.start_offset(statement.names[index + 1]),
        )
    else:
        start, end = file.end_offset(statement.names[index - 1]), file.end_offset(alias)
    if "\\" in file.text[start:end]:
        raise layout("Removing the name would remove a line continuation.")
    return workspace.edit(file.path, start, end, ""), False


def _is_string_statement(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _verify_only_the_alias_is_gone(
    old: SourceFile, new: SourceFile, found: _FoundImport, removes_the_block: bool
) -> None:
    copies = MatchingNodes()
    expected = copies.add_copy_of(old.tree)
    if removes_the_block:
        expected.body.remove(copies.of(found.module_statement))
    elif len(found.statement.names) == 1:
        block_owner = copies.of(found.block_owner)
        block = next(
            value
            for _, value in ast.iter_fields(block_owner)
            if isinstance(value, list) and copies.of(found.statement) in value
        )
        block.remove(copies.of(found.statement))
    else:
        copies.of(found.statement).names.remove(copies.of(found.alias))
    if syntax_trees.dump(expected) != syntax_trees.dump(new.tree):
        raise RefusalError(
            RefusalCodes.INTERNAL_VERIFICATION_FAILED, "More than the import changed."
        )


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
        location.file,
        location.start,
        location.selection_pattern,
        excluded_paths=excluded_paths_from_options(options),
    ),
    add_command_line_options=_add_remove_unused_import_options,
    request_from_command_line=lambda location, arguments: RemoveUnusedImportRequest(
        location.file,
        location.start,
        location.selection_pattern,
        excluded_paths=tuple(arguments.exclude),
    ),
)
