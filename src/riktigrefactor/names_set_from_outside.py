"""What else may give a module's global or a builtin its value, and whether a global is bound whenever it is read.

A name that a module has no global for is looked up in builtins, when it is read. So a name in a module means different
things at different times when the global may be unbound, when other code sets it on the module object, or when other
code adds it to builtins.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator

from riktigrefactor.dynamic_access import (
    AnalyzedWorkspace,
    code_in_a_string_may_spell,
    import_of_the_namespace_of,
    uses_of_sys_modules,
)
from riktigrefactor.imported_files import files_imported_by
from riktigrefactor.imports_of_another_file import file_that_a_new_import_may_mean
from riktigrefactor.module_import_effects import (
    names_of_submodules,
)
from riktigrefactor.module_window import code_that_may_use_before
from riktigrefactor.names_in_strings import global_may_be_rebound, path_naming_global
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import Occurrence, OccurrenceRole, Symbol, SymbolKind
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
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
    return (
        context.workspace.target.builtins_has(name)
        or name in _BUILTINS_THAT_SITE_ADDS
        or code_may_set_builtin(context, name)
    )


def code_may_set_builtin(context: AnalyzedWorkspace, name: str) -> bool:
    """Code of the workspace may add, replace, or delete the builtin of this name.

    A name that Python does not have must be spelled by the code that adds it: as `builtins.name`, or in a string.
    """
    if (
        not context.workspace.target.builtins_has(name)
        and name not in _BUILTINS_THAT_SITE_ADDS | _BUILTINS_THAT_GETTEXT_INSTALLS
        and not code_in_a_string_may_spell(context, name)
    ):
        return any(
            isinstance(parent, ast.Attribute)
            and parent.attr == name
            and not isinstance(parent.ctx, ast.Load)
            for file, node in _uses_of_the_builtins_module(context)
            for parent in (context.parents.of(file, node),)
        )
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
            yield context.file(occurrence.file), occurrence.expression_node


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


def why_builtins_may_be_replaced_in(
    context: AnalyzedWorkspace, file: SourceFile
) -> tuple[str, Location | None] | None:
    """A module that binds `__builtins__` looks up every builtin in what it binds."""
    module = context.bindings.module_of_file(file.path)
    if "__builtins__" in module.module_level_names:
        return f"{file.path} binds __builtins__", None
    found = why_global_may_be_set_from_outside(context, file, "__builtins__")
    return None if found is None else (f"{found[0]}, in {file.path}", found[1])


def why_name_may_not_be_the_builtin(
    context: AnalyzedWorkspace, occurrence: Occurrence
) -> str | None:
    """None when the name certainly reads the builtin of its spelling whenever it runs.

    The module must not bind the name, nor have a star import that may bind it: a star import of a module of the
    workspace is never trusted, and one of the standard library only when its public names are known to lack the name.
    No code may set the name on the module object or on builtins, also by a string that names it, as `mock.patch`
    takes one, or by a name that it computes.
    """
    symbol = occurrence.symbol
    name = symbol.name
    if (
        symbol.kind is not SymbolKind.BUILTIN
        or not context.workspace.target.builtins_has(name)
    ):
        return f"{name} is not a builtin of Python itself"
    if not context.bindings.is_certainly(occurrence, symbol):
        return f"{name} may be bound in the module, or by a star import"
    file = context.file(occurrence.file)
    replaced = why_builtins_may_be_replaced_in(context, file)
    if replaced is not None:
        return replaced[0]
    for use in context.bindings.module_of_file(file.path).dynamic_name_uses:
        is_standard_module = (
            use.detail.partition(".")[0] in STANDARD_LIBRARY_MODULES
            and use.detail not in context.workspace.modules
        )
        if use.kind == "star-import" and not is_standard_module:
            return f"the star import of {use.detail} may bind {name}"
    if file.is_package_initializer and f"{file.module_name}.{name}" in (
        context.workspace.modules
    ):
        return (
            f"importing the submodule {file.module_name}.{name} sets the global {name}"
        )
    if code_may_set_builtin(context, name):
        return f"code may replace builtins.{name}"
    set_from_outside = why_global_may_be_set_from_outside(context, file, name)
    if set_from_outside is not None:
        return set_from_outside[0]
    for other in context.workspace.files.values():
        for node in ast.walk(other.tree):
            if _sets_a_computed_name(node):
                return "code sets a name that it computes, which may be on builtins"
            if isinstance(node, ast.Constant) and _may_name_a_global_or_builtin(
                node.value, name
            ):
                return f"the string {node.value!r} may name {name} on builtins or on a module"
    return None


def _may_name_a_global_or_builtin(value: object, name: str) -> bool:
    """A string that mentions builtins, or has `.name` in it, as a path that `mock.patch` takes or code for `exec` may."""
    return isinstance(value, str) and (
        "builtins" in value
        or re.search(rf"\.\s*{re.escape(name)}\b", value) is not None
    )


def why_global_may_be_unbound(context: AnalyzedWorkspace, symbol: Symbol) -> str | None:
    """None when a statement that always runs binds the global before any name in its module reads it, for good."""
    occurrences = context.bindings.occurrences_of(symbol)
    reads = _reads_in_its_module(context, symbol)
    if not reads:
        return None
    if any(occurrence.role in _ROLES_THAT_UNBIND for occurrence in occurrences):
        return "it is deleted, by del or at the end of an except clause"
    if global_may_be_rebound(context, symbol):
        return "other code may delete it from the module"
    return _why_global_may_be_read_early(context, symbol, reads)


def _why_global_may_be_read_early(
    context: AnalyzedWorkspace, symbol: Symbol, reads: list[ast.Name]
) -> str | None:
    """None when a statement that always runs binds the global before any of these reads in its module."""
    file = context.bindings.modules[symbol.module].file
    definition = next(
        (
            statement
            for statement in file.tree.body
            if always_binds(statement, symbol.name)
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


def module_binds_type_before(
    context: AnalyzedWorkspace, symbol: Symbol, statement: ast.stmt
) -> bool:
    """Whether the module itself shows that the global has the value of its only definition when Python evaluates a type in
    this statement.

    Code that changes the global in another way, as `function.__globals__.pop(name)` does, is not looked for: see
    docs/limitations.md. The body of the module runs from the top, and stops when a statement raises. So a statement
    directly in it runs only after those above have succeeded, also when an import cycle or a function has run other
    code of the module before.
    """
    file = context.bindings.modules[symbol.module].file
    if not _is_bound_once_for_good(
        context, symbol
    ) or symbol.name in names_of_submodules(context.workspace, file):
        return False
    if statement in file.tree.body:
        return is_bound_above(context, symbol, statement)
    reads = _reads_in_its_module(context, symbol)
    return _why_global_may_be_read_early(context, symbol, reads) is None


def is_bound_above(
    context: AnalyzedWorkspace, symbol: Symbol, statement: ast.stmt
) -> bool:
    """Whether a statement directly in the module, above this one, is the only one that binds the global, for good."""
    body = context.bindings.modules[symbol.module].file.tree.body
    above = body[: body.index(statement)]
    return _is_bound_once_for_good(context, symbol) and any(
        always_binds(one, symbol.name) for one in above
    )


def _is_bound_once_for_good(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    bindings = context.bindings
    return len(bindings.binding_occurrences_of(symbol)) == 1 and not any(
        one.role in _ROLES_THAT_UNBIND for one in bindings.occurrences_of(symbol)
    )


def _reads_in_its_module(context: AnalyzedWorkspace, symbol: Symbol) -> list[ast.Name]:
    file = context.bindings.modules[symbol.module].file
    return [
        o.node
        for o in context.bindings.occurrences_of(symbol)
        if o.file == file.path and isinstance(o.node, ast.Name) and _reads(o.role)
    ]


def _reads(role: OccurrenceRole) -> bool:
    return role in (OccurrenceRole.READ, OccurrenceRole.AUGMENTED_WRITE)


def always_binds(statement: ast.stmt, name: str) -> bool:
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
    named = path_naming_global(
        context, Symbol(SymbolKind.BINDING, file.module_key, (), name)
    )
    if named is not None:
        return f"{named.description} may set {name} on the module", named.location
    may_get_module_by_name = (
        next(uses_of_sys_modules(context), None) is not None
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
                if may_get_module_by_name and node.value == name:
                    location = other.location_of_node(node)
            elif isinstance(node, ast.keyword):  # `namespace.update(name=value)`
                if may_get_module_by_name and node.arg == name:
                    location = other.location_of_node(node.value)
            elif may_get_module_by_name and _sets_a_computed_name(node):
                location = other.location_of_node(node)
            if location is not None:
                return f"this may set {name} on the module", location
    return None


def why_unspelled_global_may_be_set(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> tuple[str, Location | None] | None:
    """Code that may give the module a global whose name nothing in the workspace spells (see spelled_names.py): a star
    import of a module that is not proven to lack the name, or code that computes names, such as
    `globals().update(settings)`.
    """
    location = star_import_that_may_bind(context, file, name)
    if location is not None:
        return f"a star import may bind {name} as well", location
    if file.module_key in context.bindings.meanings.modules_set_by_computed_names:
        return "code sets globals of the module whose names it computes", None
    location = import_of_the_namespace_of(context, file.module_key)
    if location is not None:
        return "code imports the namespace of the module", location
    return None


def why_new_global_is_used_elsewhere(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> tuple[str, Location | None] | None:
    """Code of another file that reads, sets, or imports the name on the module, which has no such global yet."""
    found = {
        Symbol(kind, file.module_key, (), name)
        for kind in (SymbolKind.BINDING, SymbolKind.UNRESOLVED_NAME)
    }
    for occurrence in context.bindings.occurrences:
        if occurrence.file != file.path and not found.isdisjoint(
            (occurrence.symbol, *occurrence.alternatives)
        ):
            other = context.file(occurrence.file)
            return (
                f"{occurrence.file} uses {name} of the module",
                other.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )
    if context.bindings.global_is_set_by_name_elsewhere(file.module_key, name):
        return f"other code sets {name} on the module", None
    return None


def why_builtin_may_be_hidden_in(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> tuple[str, Location | None] | None:
    """What may give the module a global of the builtin's name, which it does not bind in its own statements: a star
    import, or code elsewhere, as `mock.patch("shop.open")` does. Code that moves out of the module, or into it, would
    then look the name up in other globals.
    """
    bindings = context.bindings
    star_import = star_import_that_may_bind(context, file, name)
    if star_import is not None:
        return f"a star import in {file.path} may bind it", star_import
    for hiding in (name, "__builtins__"):
        symbol = Symbol(SymbolKind.UNRESOLVED_NAME, file.module_key, (), hiding)
        if (
            hiding in bindings.module_of_file(file.path).module_level_names
            or bindings.global_is_set_by_name_elsewhere(file.module_key, hiding)
            or bindings.meanings.of_symbol(symbol).is_open
        ):
            return f"code may set {hiding} on the module", None
        named = path_naming_global(context, symbol)
        if named is not None:
            return f"{named.description} may set {hiding} on the module", named.location
    if bindings.module_object_may_be_changed(file.module_key):
        for other in context.workspace.files.values():
            for node in ast.walk(other.tree):
                if isinstance(node, ast.Call) and _gives_a_computed_name(node):
                    return (
                        "code sets a name that it computes, which may be on the module",
                        other.location_of_node(node),
                    )
    return None


def _gives_a_computed_name(call: ast.Call) -> bool:
    """`setattr(module, name, value)`, `monkeypatch.setattr(module, name, value)`, `mock.patch.object(module, name)`"""
    function = getattr(call.func, "id", getattr(call.func, "attr", None))
    if function not in _FUNCTIONS_THAT_SET_OR_DELETE and not (
        function == "object" and isinstance(call.func, ast.Attribute)
    ):
        return False
    on_itself = (
        call.args
        and isinstance(call.args[0], ast.Name)
        and call.args[0].id in ("self", "cls")
    )
    return (
        not on_itself
        and len(call.args) > 1
        and not (
            isinstance(call.args[1], ast.Constant)
            or (len(call.args) == 2 and isinstance(call.args[0], ast.Constant))
        )
    )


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
        or name in names_of_submodules(context.workspace, file)
        or module_name.partition(".")[0] in STANDARD_LIBRARY_MODULES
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
