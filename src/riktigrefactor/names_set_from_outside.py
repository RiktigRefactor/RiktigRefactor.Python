"""What else may give a module's global or a builtin its value, and whether a global is bound whenever it is read.

A name that a module has no global for is looked up in builtins, when it is read. So a name in a module means different
things at different times when the global may be unbound, when other code sets it on the module object, or when other
code adds it to builtins.
"""

import ast
import builtins
import sys
from collections.abc import Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace, sys_modules_reads
from riktigrefactor.imports_of_another_file import file_that_a_new_import_may_mean
from riktigrefactor.module_import_effects import names_the_file_may_be_imported_as
from riktigrefactor.module_window import code_that_may_use_before
from riktigrefactor.move_to_module import files_imported_by
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.workspace import SourceFile

_BUILTINS_THAT_SITE_ADDS = {"copyright", "credits", "exit", "help", "license", "quit"}
_BUILTINS_THAT_GETTEXT_INSTALLS = {"_", "gettext", "ngettext", "pgettext", "npgettext"}
_ROLES_THAT_UNBIND = {
    OccurrenceRole.DELETE,
    OccurrenceRole.ATTRIBUTE_DELETE,
    OccurrenceRole.EXCEPT_NAME,
}
_FUNCTIONS_THAT_SET_OR_DELETE = {"setattr", "delattr"}
_FUNCTIONS_THAT_ONLY_READ = {
    "getattr",
    "hasattr",
    "dir",
    "print",
    "repr",
    "str",
    "id",
    "isinstance",
}


def may_be_a_builtin(context: AnalyzedWorkspace, name: str) -> bool:
    """Python or site defines it, or code of the workspace may add it to builtins."""
    if hasattr(builtins, name) or name in _BUILTINS_THAT_SITE_ADDS:
        return True
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and node.value in (
                "builtins",
                f"builtins.{name}",
            ):
                return True
            if name in _BUILTINS_THAT_GETTEXT_INSTALLS and _names_install(node):
                return True
    for file, node in _uses_of_the_builtins_module(context):
        parent = context.parents.of(file, node)
        if isinstance(parent, ast.Attribute) and parent.value is node:
            is_set = not isinstance(parent.ctx, ast.Load) and parent.attr == name
            if is_set or parent.attr == "__dict__":
                return True
        elif not _is_call_that_leaves_attribute_alone(parent, node, name):
            return True
    return False


def _names_install(node: ast.AST) -> bool:
    if isinstance(node, ast.alias):
        return node.name == "install"
    return isinstance(node, ast.Attribute) and node.attr == "install"


def _uses_of_the_builtins_module(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[SourceFile, ast.expr]]:
    for occurrence in context.bindings.occurrences:
        if occurrence.role not in (OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ):
            continue
        builtins_module = Symbol(SymbolKind.EXTERNAL, "builtins", (), "")
        is_module = builtins_module in context.bindings.possible_origins_of(
            occurrence.symbol
        )
        if is_module or occurrence.source_name == "__builtins__":
            yield context.file(occurrence.file), occurrence.node


def _is_call_that_leaves_attribute_alone(
    call: ast.AST | None, module: ast.expr, name: str
) -> bool:
    if (
        not isinstance(call, ast.Call)
        or not isinstance(call.func, ast.Name)
        or not call.args
        or call.args[0] is not module
    ):
        return False
    if (
        call.func.id in _FUNCTIONS_THAT_SET_OR_DELETE
        and len(call.args) > 1
        and isinstance(call.args[1], ast.Constant)
    ):
        return call.args[1].value != name
    return call.func.id in _FUNCTIONS_THAT_ONLY_READ


def why_global_may_be_unbound(context: AnalyzedWorkspace, symbol: Symbol) -> str | None:
    """None when a statement that always runs binds the global before any name in its module reads it, for good."""
    bindings = context.bindings
    file = bindings.modules[symbol.module].file
    occurrences = bindings.occurrences_of(symbol)
    reads = [
        o.node
        for o in occurrences
        if o.file == file.path and isinstance(o.node, ast.Name) and _reads(o.role)
    ]
    if not reads:
        return None
    if any(occurrence.role in _ROLES_THAT_UNBIND for occurrence in occurrences):
        return "it is deleted, by del or at the end of an except clause"
    if bindings.global_may_be_rebound_elsewhere(symbol):
        return "other code may delete it from the module"
    definition = next(
        (
            statement
            for statement in file.tree.body
            if _always_binds(statement, symbol.name)
        ),
        None,
    )
    if definition is None:
        return "no statement that always runs binds it"
    early = code_that_may_use_before(context, file, reads, definition)
    if early is not None:
        return f"line {file.location_of_node(early).start.line} may read it before line {definition.lineno} binds it"
    imports_before = any(
        isinstance(node, (ast.Import, ast.ImportFrom))
        for statement in file.tree.body[: file.tree.body.index(definition)]
        for node in ast.walk(statement)
    )
    if imports_before and file.path in files_imported_by(context.workspace, file):
        return f"an import cycle may run code of {file.path} before line {definition.lineno} binds it"
    return None


def _reads(role: OccurrenceRole) -> bool:
    return role in (OccurrenceRole.READ, OccurrenceRole.AUGMENTED_WRITE)


def _always_binds(statement: ast.stmt, name: str) -> bool:
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return statement.name == name
    if isinstance(statement, (ast.Import, ast.ImportFrom)):
        return any(
            (alias.asname or alias.name.partition(".")[0]) == name
            for alias in statement.names
        )
    if isinstance(statement, ast.Assign):
        targets = statement.targets
    elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
        targets = [statement.target]
    else:
        return False
    return any(
        isinstance(node, ast.Name)
        and isinstance(node.ctx, ast.Store)
        and node.id == name
        for target in targets
        for node in ast.walk(target)
    )


def why_global_may_be_set_from_outside(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> tuple[str, Location | None] | None:
    """Code that may set or delete the name on the module object, whether or not the module has such a global itself."""
    bindings = context.bindings
    if bindings.global_is_set_by_name_elsewhere(file.module_key, name):
        return f"other code sets {name} on the module", None
    if bindings.module_object_may_be_changed(file.module_key):
        return (
            "the module object or its namespace is used as a value, through which other code may set any name",
            None,
        )
    dotted_names = {
        f"{module}.{name}" for module in names_the_file_may_be_imported_as(file)
    }
    may_get_module_by_name = (
        next(sys_modules_reads(context), None) is not None
        or bindings.any_module_may_be_changed()
    )
    for other in context.workspace.files.values():
        module = bindings.module_of_file(other.path)
        for node in ast.walk(other.tree):
            location = None
            if (
                isinstance(node, ast.Attribute)
                and node.attr == name
                and not isinstance(node.ctx, ast.Load)
            ):
                is_own_attribute = isinstance(
                    node.value, ast.Name
                ) and node.value.id in ("self", "cls")
                is_on_unknown_object = any(
                    o.symbol.kind is SymbolKind.ATTRIBUTE
                    for o in module.occurrences_of_node(node)
                )
                if is_on_unknown_object and not is_own_attribute:
                    location = other.location_of_node(node)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in dotted_names or (
                    may_get_module_by_name and node.value == name
                ):
                    location = other.location_of_node(node)
            elif may_get_module_by_name and _sets_a_computed_name(node):
                location = other.location_of_node(node)
            if location is not None:
                return f"this may set {name} on the module", location
    return None


def _sets_a_computed_name(node: ast.AST) -> bool:
    if not (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FUNCTIONS_THAT_SET_OR_DELETE
    ):
        return False
    if (
        node.args
        and isinstance(node.args[0], ast.Name)
        and node.args[0].id in ("self", "cls")
    ):
        return False
    return len(node.args) < 2 or not isinstance(node.args[1], ast.Constant)


def star_import_that_may_bind(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> Location | None:
    """A `from m import *` in the file, where `m` is not proven to lack the name."""
    for use in context.bindings.module_of_file(file.path).dynamic_name_uses:
        if use.kind == "star-import" and _may_have_global(
            context, file, use.detail, name, set()
        ):
            return file.location_of_offsets(use.start_offset, use.end_offset)
    return None


def _may_have_global(
    context: AnalyzedWorkspace,
    importer: SourceFile,
    module_name: str,
    name: str,
    seen: set[str],
) -> bool:
    """Whether the module that `importer` gets by the name may have the global.

    The import means the file of the workspace only when Python finds that file first: not the standard library's own
    module of that name, which comes before the files of an installed package or of `src`, and not another file
    of the workspace with the name, which the directory of a script or a change to the import path puts first.
    """
    if module_name in seen:
        return False
    seen.add(module_name)
    file = context.workspace.modules.get(module_name)
    if (
        file is None
        or f"{module_name}.{name}" in context.workspace.modules
        or module_name.partition(".")[0] in sys.stdlib_module_names
        or file_that_a_new_import_may_mean(context, importer, file) is not None
    ):
        return True
    module = context.bindings.module_of_file(file.path)
    if (
        name in module.module_level_names
        or why_global_may_be_set_from_outside(context, file, name) is not None
    ):
        return True
    return any(
        use.kind != "star-import"
        or _may_have_global(context, file, use.detail, name, seen)
        for use in module.dynamic_name_uses
    )
