"""Finds code that may use a name by its spelling at run time, which no refactoring can follow."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from riktigrefactor.frames_of_python import uses_of_frames
from riktigrefactor.module_attributes import reading_it_lets_the_module_escape
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    attribute_names_spelled_by,
    is_dunder_name,
)
from riktigrefactor.workspace import SourceFile, Workspace

_SCOPE_BASED_DYNAMIC_BUILTINS = {"eval", "exec", "compile"}
_LOCALS_BUILTINS = {"locals", "vars", "dir"}
_DYNAMIC_BUILTIN_NAMES = _SCOPE_BASED_DYNAMIC_BUILTINS | _LOCALS_BUILTINS | {"globals"}
_FRAME_ATTRIBUTES_REACHING_ANY_LOCALS = {
    "_getframe",
    "currentframe",
    "_current_frames",
    "f_locals",
    "f_back",
}
_FRAME_ATTRIBUTES_REACHING_GLOBALS = {"f_globals", "__globals__"}
_GETATTR_FAMILY = {"getattr", "setattr", "delattr", "hasattr"}
_ATTRIBUTES_LISTING_A_NAMESPACE = frozenset({"__dict__", "__globals__", "f_globals"})
_FUNCTIONS_LISTING_A_NAMESPACE = frozenset(
    {"vars", "dir", "getmembers", "getmembers_static"}
)
_FUNCTIONS_MAKING_A_MODULE = {
    "exec_module", "importfile", "load_module", "load_source", "locate", "module_from_spec", "safeimport", "spec_from_file_location",
    "spec_from_loader", "run_module", "run_path",
}  # fmt: skip
"""Of importlib.util, of loaders, of pydoc, and of runpy; they are known by these names alone, on any object."""
_FUNCTIONS_RETURNING_A_MODULE = (
    ("importlib", "import_module"),
    ("importlib", "__import__"),
    ("importlib", "reload"),
    ("inspect", "getmodule"),
    ("pkgutil", "resolve_name"),
    ("runpy", "run_module"),
    ("runpy", "run_path"),
)


class _Parents:
    """Parent of each ast node, per file."""

    def __init__(self) -> None:
        self._by_file: dict[str, dict[int, ast.AST]] = {}

    def of(self, file: SourceFile, node: ast.AST) -> ast.AST | None:
        parents = self._by_file.get(file.path)
        if parents is None:
            parents = {}
            for parent in ast.walk(file.tree):
                for child in ast.iter_child_nodes(parent):
                    parents[id(child)] = parent
            self._by_file[file.path] = parents
        return parents.get(id(node))


@dataclass
class AnalyzedWorkspace:
    workspace: Workspace
    bindings: WorkspaceBindings
    parents: _Parents = field(default_factory=_Parents)
    cache: dict = field(default_factory=dict)

    def file(self, path: str) -> SourceFile:
        return self.workspace.files[path]


def is_in_function(context: AnalyzedWorkspace, file: SourceFile, node: ast.AST) -> bool:
    parent = context.parents.of(file, node)
    while parent is not None:
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return True
        if isinstance(parent, ast.ClassDef):
            return False
        parent = context.parents.of(file, parent)
    return False


def find_dynamic_access(
    context: AnalyzedWorkspace, symbols: Iterable[Symbol], new_name: str | None = None
) -> Iterator[tuple[DynamicAccess, str, Location | None]]:
    """Yields the kind, a description, and the location of each code that may use one of the symbols by its spelling.

    `new_name` is also looked for in the strings that are given to the runtime: after the rename, those would
    find something else.
    """
    symbols = list(symbols)
    global_symbols = [symbol for symbol in symbols if symbol.is_module_global]
    global_modules = {symbol.module for symbol in global_symbols}
    for use in context.bindings.dynamic_name_uses():
        file = context.file(use.file)
        if use.kind == "star-import":
            if global_symbols and (
                file.module_key in global_modules
                or not global_modules.isdisjoint(
                    context.bindings.modules_of_star_import(use)
                )
            ):
                yield (
                    DynamicAccess.STAR_IMPORT,
                    f"a `from {use.detail} import *` in {use.file}",
                    file.location_of_offsets(use.start_offset, use.end_offset),
                )
    for builtin_name, occurrence in _dynamic_builtin_reads(context):
        if _dynamic_builtin_may_use(context, builtin_name, occurrence, symbols):
            file = context.file(occurrence.file)
            access = access_of_builtin(context, builtin_name, occurrence)
            yield (
                access,
                f"a use of {builtin_name} in {occurrence.file}",
                file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )
    for file, node, attribute in _frame_introspections(context, bool(global_symbols)):
        if attribute in _FRAME_ATTRIBUTES_REACHING_GLOBALS:
            access = DynamicAccess.GLOBALS
        else:
            access = DynamicAccess.FRAMES
        yield (
            access,
            f"the frame or namespace access .{attribute} in {file.path}",
            file.location_of_node(node),
        )
    if any(symbol.kind is not SymbolKind.ATTRIBUTE for symbol in symbols):
        for file, node, written in uses_of_frames(context):
            description = f"{written} in {file.path}, which can give a frame, a traceback, or the cells of a closure,"
            yield DynamicAccess.FRAMES, description, file.location_of_node(node)
    if global_symbols:
        yield from _find_name_strings_given_to_the_runtime(
            context, global_symbols, new_name
        )
        for description, location in _find_replacements_of_module(
            context, global_modules
        ):
            yield DynamicAccess.IMPORT_MODULE, description, location
        for occurrence in sys_modules_reads(context):
            file = context.file(occurrence.file)
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield (
                DynamicAccess.SYS_MODULES,
                f"a use of sys.modules in {file.path}",
                location,
            )
        names = {symbol.name for symbol in global_symbols}
        if new_name is not None:
            names.add(new_name)
        for occurrence in _attributes_of_what_may_be_a_module(
            context, global_modules, names
        ):
            file = context.file(occurrence.file)
            description = f"{file.text_of(occurrence.node)} in {file.path}, which may or may not be a name of the module,"
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield DynamicAccess.IMPORT_MODULE, description, location
        for description, location in find_module_objects_used_as_values(
            context, global_modules, names
        ):
            yield DynamicAccess.IMPORT_MODULE, description, location
        if not any(module_object_by_name_may_reach(context, name) for name in names):
            return
        for function_name, occurrence in _module_importing_function_reads(context):
            file = context.file(occurrence.file)
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield (
                DynamicAccess.IMPORT_MODULE,
                f"a use of {function_name} in {file.path}",
                location,
            )
        for occurrence in reads_that_make_a_module(context):
            file = context.file(occurrence.file)
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            description = f"a use of {occurrence.source_name} in {file.path}, which can make a module from a file,"
            yield DynamicAccess.IMPORT_MODULE, description, location


def reads_that_make_a_module(context: AnalyzedWorkspace) -> Iterator[Occurrence]:
    """Every read of a function that runs a file and gives its module or its globals."""
    for occurrence in context.bindings.occurrences:
        if (
            occurrence.role in _ROLES_THAT_GET_A_FUNCTION
            and occurrence.source_name in _FUNCTIONS_MAKING_A_MODULE
        ):
            yield occurrence


_ROLES_THAT_GET_A_FUNCTION = {
    OccurrenceRole.ATTRIBUTE_READ,
    OccurrenceRole.IMPORT_SOURCE_NAME,
}


def _attributes_of_what_may_be_a_module(
    context: AnalyzedWorkspace, modules: set[str], names: set[str]
) -> Iterator[Occurrence]:
    for occurrence in context.bindings.occurrences:
        if (
            occurrence.symbol.kind is SymbolKind.ATTRIBUTE
            and occurrence.source_name in names
        ):
            if any(member.module in modules for member in occurrence.alternatives):
                yield occurrence


def module_object_by_name_may_reach(context: AnalyzedWorkspace, name: str) -> bool:
    """True when code that gets a module object from a string may reach the module's global of this name.

    It is taken to do so only where the workspace spells the name, as an attribute or a string, or may read a
    module's namespace as a whole (see docs/limitations.md for names computed at run time).
    """
    if (
        next(find_uses_of_the_spelling_outside_the_binding_model(context, name), None)
        is not None
    ):
        return True
    return _some_module_namespace_may_be_read_whole(context)


def find_module_objects_used_as_values(
    context: AnalyzedWorkspace, modules: set[str], names: set[str]
) -> Iterator[tuple[str, Location]]:
    """Uses of a module, or a package that holds it, after which `x.name` may read its global for an unknown `x`.

    `for module in [lib]: module.describe()` is one, and so is a name that is bound to the module only sometimes.
    Nothing is yielded unless the workspace spells one of the names where the binding model cannot follow it.
    """
    if not any(
        _is_spelled_outside_the_binding_model_and_dunder_all(context, name)
        for name in sorted(names)
    ):
        return
    yield from _star_imports_binding_one_of(context, modules)
    is_checked_by_a_type = type_or_pattern_looking_for(context, names) is not None
    for occurrence in context.bindings.occurrences:
        origins = context.bindings.possible_origins_of(occurrence.symbol)
        module = next(
            (
                origin.module
                for origin in origins
                if _is_module_or_its_package(origin, modules)
            ),
            None,
        )
        file = context.file(occurrence.file)
        location = file.location_of_offsets(
            occurrence.start_offset, occurrence.end_offset
        )
        if occurrence.role in (OccurrenceRole.READ, OccurrenceRole.ATTRIBUTE_READ):
            parent = context.parents.of(file, occurrence.node)
            is_base_of_attribute = (
                isinstance(parent, ast.Attribute)
                and parent.value is occurrence.node
                and not _attribute_lets_the_module_escape(context, file, parent)
            )
            if (
                module is not None
                and not is_base_of_attribute
                and (
                    not _is_first_argument_of_a_builtin(
                        context, file, occurrence.node, parent
                    )
                    or (
                        is_checked_by_a_type
                        and getattr(parent.func, "id", "") == "isinstance"
                    )  # type: ignore[union-attr]
                )
            ):
                yield f"the module {module} used as a value in {file.path}", location
        elif occurrence.role is OccurrenceRole.IMPORT_BINDING:
            is_in_class = (
                occurrence.scope.kind is ScopeKind.CLASS
            )  # reached as `self.lib`
            if (
                not is_in_class
                and len(origins) == 1
                and next(iter(origins)).kind is not SymbolKind.BINDING
            ):
                continue
            if _import_names_one_of(context, file, occurrence.node, modules):
                if is_in_class:
                    yield (
                        f"the module {occurrence.source_name} as an attribute of a class in {file.path}",
                        location,
                    )
                    continue
                yield (
                    f"{occurrence.source_name} in {file.path}, which is not always the same module,",
                    location,
                )


def _attribute_lets_the_module_escape(
    context: AnalyzedWorkspace, file: SourceFile, attribute: ast.Attribute
) -> bool:
    """`lib.__getattribute__`, `lib.__setattr__` and the like hand out the namespace, as the module itself would."""
    if not isinstance(attribute.ctx, ast.Load):
        return False
    symbols = [
        o.symbol
        for o in context.bindings.module_of_file(file.path).occurrences_of_node(
            attribute
        )
    ]
    is_bound = any(
        symbol.kind in (SymbolKind.BINDING, SymbolKind.MODULE) for symbol in symbols
    )
    return reading_it_lets_the_module_escape(attribute.attr, is_bound)


def _find_replacements_of_module(
    context: AnalyzedWorkspace, modules: set[str]
) -> Iterator[tuple[str, Location]]:
    """`pkg.lib = fake`, `setattr(pkg, "lib", fake)`, or `patch("pkg.lib")`: `pkg.lib.name` may then be of another object."""
    bindings = context.bindings
    for occurrence in bindings.occurrences:
        if occurrence.role not in (
            OccurrenceRole.ATTRIBUTE_WRITE,
            OccurrenceRole.ATTRIBUTE_DELETE,
        ):
            continue
        if any(
            _is_module_or_its_package(origin, modules)
            for origin in bindings.possible_origins_of(occurrence.symbol)
        ):
            location = context.file(occurrence.file).location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield (
                f"an assignment of {occurrence.source_name} in {occurrence.file}, which replaces a module,",
                location,
            )
    for file in context.workspace.files.values():
        module = bindings.module_of_file(file.path)
        for call in ast.walk(file.tree):
            if not isinstance(call, ast.Call) or not call.args:
                continue
            function = getattr(call.func, "id", getattr(call.func, "attr", None))
            if function not in _FUNCTIONS_REPLACING_AN_ATTRIBUTE:
                continue
            first = call.args[0]
            replaced: Symbol | None = None
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                replaced = _symbol_at_dotted_path(context, first.value)
            elif (
                len(call.args) > 1
                and isinstance(call.args[1], ast.Constant)
                and isinstance(call.args[1].value, str)
            ):
                for occurrence in module.occurrences_of_node(first):
                    for origin in bindings.possible_origins_of(occurrence.symbol):
                        if origin.kind is SymbolKind.MODULE:
                            replaced = _symbol_at_dotted_path(
                                context, f"{origin.module}.{call.args[1].value}"
                            )
            if replaced is not None and any(
                _is_module_or_its_package(origin, modules)
                for origin in bindings.possible_origins_of(replaced)
            ):
                yield (
                    f"a use of {function} in {file.path}, which replaces a module,",
                    file.location_of_node(call),
                )


_FUNCTIONS_REPLACING_AN_ATTRIBUTE = {"delattr", "object", "patch", "setattr"}


def _symbol_at_dotted_path(context: AnalyzedWorkspace, path: str) -> Symbol | None:
    """The module, or the global of a module, that `package.module.name` is."""
    module_name, _, name = path.rpartition(".")
    file = context.workspace.modules.get(module_name)
    if (
        file is not None
        and name in context.bindings.modules[file.module_key].module_level_names
    ):
        return Symbol(SymbolKind.BINDING, file.module_key, (), name)
    if module_name and (
        path in context.workspace.modules
        or any(m.startswith(f"{path}.") for m in context.workspace.modules)
    ):
        return Symbol(SymbolKind.MODULE, path, (), "")
    return None


def _star_imports_binding_one_of(
    context: AnalyzedWorkspace, modules: set[str]
) -> Iterator[tuple[str, Location]]:
    """`from pkg import *` where a global of `pkg` is the module, which the importing file then has by that name."""
    for use in context.bindings.dynamic_name_uses():
        if use.kind != "star-import":
            continue
        imported = context.bindings.modules_of_star_import(use)
        files = [context.bindings.meanings.file_of_module(m) for m in imported]
        bound = [
            origin
            for file in files
            if file is not None
            for name in context.bindings.modules[file.module_key].module_level_names
            for origin in context.bindings.possible_origins_of(
                Symbol(SymbolKind.BINDING, file.module_key, (), name)
            )
        ]
        bound += [
            Symbol(SymbolKind.MODULE, m, (), "")
            for m in modules
            for package in imported
            if m.startswith(f"{package}.")
        ]
        if any(_is_module_or_its_package(origin, modules) for origin in bound):
            location = context.file(use.file).location_of_offsets(
                use.start_offset, use.end_offset
            )
            yield (
                f"a `from {use.detail} import *` in {use.file}, which may bind the module,",
                location,
            )


def _is_spelled_outside_the_binding_model_and_dunder_all(
    context: AnalyzedWorkspace, name: str
) -> bool:
    """As find_uses_of_the_spelling_outside_the_binding_model, but without the strings in statements about `__all__`."""
    about_dunder_all: set[Location] = set()
    for file in context.workspace.files.values():
        for statement in ast.walk(file.tree):
            if not isinstance(
                statement,
                (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Assert),
            ):
                continue
            nodes = list(ast.walk(statement))
            if any(
                "__all__" in (getattr(node, "id", None), getattr(node, "attr", None))
                for node in nodes
            ):
                about_dunder_all.update(
                    file.location_of_node(node)
                    for node in nodes
                    if isinstance(node, ast.Constant)
                )
    return any(
        location not in about_dunder_all
        for _, location in find_uses_of_the_spelling_outside_the_binding_model(
            context, name
        )
    )


_BUILTINS_USING_A_MODULE_WITHOUT_KEEPING_IT = {
    "print",
    "repr",
    "str",
    "id",
    "isinstance",
    "dir",
    "vars",
}


def _is_first_argument_of_a_builtin(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, parent: ast.AST | None
) -> bool:
    """`getattr(lib, ...)` and `vars(lib)`, which are checked on their own, and `print(lib)`, which reads no global of it."""
    if not (isinstance(parent, ast.Call) and parent.args and parent.args[0] is node):
        return False
    allowed = set(_BUILTINS_USING_A_MODULE_WITHOUT_KEEPING_IT)
    if len(parent.args) > 1 and isinstance(parent.args[1], ast.Constant):
        allowed |= _GETATTR_FAMILY
    callee = context.bindings.module_of_file(file.path).occurrences_of_node(parent.func)
    return any(
        o.symbol.kind is SymbolKind.BUILTIN and o.symbol.name in allowed for o in callee
    )


def _is_module_or_its_package(symbol: Symbol, modules: set[str]) -> bool:
    return symbol.kind is SymbolKind.MODULE and any(
        module == symbol.module or module.startswith(f"{symbol.module}.")
        for module in modules
    )


def _import_names_one_of(
    context: AnalyzedWorkspace, file: SourceFile, alias: ast.alias, modules: set[str]
) -> bool:
    if isinstance(context.parents.of(file, alias), ast.Import):
        return any(
            module == alias.name or module.startswith(f"{alias.name}.")
            for module in modules
        )
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(alias)
    return any(
        _is_module_or_its_package(origin, modules)
        for o in occurrences
        for origin in context.bindings.possible_origins_of(o.symbol)
    )


def _some_module_namespace_may_be_read_whole(context: AnalyzedWorkspace) -> bool:
    """`m.__dict__`, `vars(m)`, `dir(m)`, `inspect.getmembers(m)`, and the like, for any expression `m`."""
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if any(
                attribute in _ATTRIBUTES_LISTING_A_NAMESPACE
                for attribute in attribute_names_spelled_by(node)
            ):
                return True
            if isinstance(node, ast.Name) and node.id in _FUNCTIONS_LISTING_A_NAMESPACE:
                return True
            if (
                isinstance(node, ast.Attribute)
                and node.attr in _FUNCTIONS_LISTING_A_NAMESPACE
            ):
                return True
    return False


def runpy_reads(context: AnalyzedWorkspace) -> Iterator[Occurrence]:
    """Every read of `runpy.run_path` and `runpy.run_module`: they return the globals of the code that they run, which
    the program can go through and call without spelling a name.
    """
    for function in ("run_path", "run_module"):
        yield from _reads_of_module_member(context, "runpy", function)


def sys_modules_reads(context: AnalyzedWorkspace) -> Iterator[Occurrence]:
    """Every read of `sys.modules`, however imported: a module object taken from it can reach any global by its name."""
    return _reads_of_module_member(context, "sys", "modules")


def _module_importing_function_reads(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[str, Occurrence]]:
    """Every read of a function that returns the module named by a string: its globals are then reachable by name."""
    for module_name, function_name in _FUNCTIONS_RETURNING_A_MODULE:
        for occurrence in _reads_of_module_member(context, module_name, function_name):
            yield f"{module_name}.{function_name}", occurrence
    for occurrence in _reads_of_module_member(context, "builtins", "__import__"):
        yield "__import__", occurrence


def _reads_of_module_member(
    context: AnalyzedWorkspace, module_name: str, member_name: str
) -> Iterator[Occurrence]:
    """Every read of the member, whether as an attribute of the module, imported from it, or as a builtin."""
    for occurrence in context.bindings.occurrences:
        if occurrence.role is OccurrenceRole.READ:
            origins = context.bindings.possible_origins_of(occurrence.symbol)
            is_builtin_member = (
                module_name == "builtins"
                and Symbol(SymbolKind.BUILTIN, "", (), member_name) in origins
            )
            if (
                is_builtin_member
                or Symbol(SymbolKind.EXTERNAL, module_name, (), member_name) in origins
            ):
                yield occurrence
        elif (
            occurrence.role is OccurrenceRole.ATTRIBUTE_READ
            and occurrence.source_name == member_name
        ):
            if _is_attribute_of_module(context, occurrence, module_name):
                yield occurrence


def _is_attribute_of_module(
    context: AnalyzedWorkspace, attribute_occurrence: Occurrence, module_name: str
) -> bool:
    base = attribute_occurrence.node.value
    if not isinstance(base, ast.Name):
        return False
    module = context.bindings.module_of_file(attribute_occurrence.file)
    external_module = Symbol(SymbolKind.EXTERNAL, module_name, (), "")
    return any(
        external_module in context.bindings.possible_origins_of(o.symbol)
        for o in module.occurrences_of_node(base)
    )


def suggestion_to_allow(access: DynamicAccess) -> str:
    return (
        f"To rename anyway, which can change behavior, set the option {access.value}."
    )


def access_of_builtin(
    context: AnalyzedWorkspace, builtin_name: str, occurrence: Occurrence
) -> DynamicAccess:
    """The kind of access that a read of eval, exec, compile, globals, locals, vars, or dir is."""
    if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
        return DynamicAccess.EVAL
    if builtin_name == "globals":
        return DynamicAccess.GLOBALS
    if builtin_name == "vars":
        parent = context.parents.of(context.file(occurrence.file), occurrence.node)
        if (
            isinstance(parent, ast.Call)
            and parent.func is occurrence.node
            and parent.args
        ):
            return DynamicAccess.NAMESPACE_DICT
    return DynamicAccess.LOCALS


def _dynamic_builtin_reads(context: AnalyzedWorkspace) -> list[tuple[str, Occurrence]]:
    """Every read of eval, exec, compile, globals, locals, vars, or dir (`dir()` without arguments only), however spelled.

    That includes `builtins.eval`, `from builtins import eval`, and an alias: `g = globals`.
    """
    cached = context.cache.get("dynamic-builtin-reads")
    if cached is not None:
        return cached
    bindings = context.bindings
    reads: list[tuple[str, Occurrence]] = []
    for occurrence in bindings.occurrences:
        if occurrence.role is OccurrenceRole.READ:
            for origin in bindings.possible_origins_of(occurrence.symbol):
                is_builtin = origin.kind is SymbolKind.BUILTIN or (
                    origin.kind is SymbolKind.EXTERNAL and origin.module == "builtins"
                )
                if is_builtin and origin.name in _DYNAMIC_BUILTIN_NAMES:
                    reads.append((origin.name, occurrence))
        elif (
            occurrence.role is OccurrenceRole.ATTRIBUTE_READ
            and occurrence.source_name in _DYNAMIC_BUILTIN_NAMES
            and _is_builtins_namespace(context, occurrence)
        ):
            reads.append((occurrence.source_name, occurrence))
    kept = []
    for name, occurrence in reads:
        if name == "compile" and _is_called_with_the_result_discarded(
            context, occurrence
        ):
            continue
        if name == "dir":
            file = context.file(occurrence.file)
            node = occurrence.node
            parent = context.parents.of(file, node)
            if (
                isinstance(parent, ast.Call)
                and parent.func is node
                and (parent.args or parent.keywords)
            ):
                continue
        kept.append((name, occurrence))
    context.cache["dynamic-builtin-reads"] = kept
    return kept


def is_called_directly(context: AnalyzedWorkspace, occurrence: Occurrence) -> bool:
    """False for a builtin used as a value, which code anywhere can call under another name: `e = eval`."""
    call = context.parents.of(context.file(occurrence.file), occurrence.node)
    return isinstance(call, ast.Call) and call.func is occurrence.node


def uses_of_callers_scope(
    context: AnalyzedWorkspace,
) -> Iterator[tuple[str, Occurrence]]:
    """Every read of a builtin that sees the variables of the function that calls it."""
    for name, occurrence in _dynamic_builtin_reads(context):
        if name not in ("globals", "compile"):
            yield name, occurrence
    for occurrence in context.bindings.occurrences:
        is_super = (
            occurrence.symbol.kind is SymbolKind.BUILTIN
            and occurrence.symbol.name == "super"
        )
        if is_super and not is_called_directly(context, occurrence):
            yield "super", occurrence


def use_of_frame_locals_reached_from(
    context: AnalyzedWorkspace, file: SourceFile, start: int, end: int
) -> Occurrence | None:
    """A read of `f_locals` in the text, or in a function or class of the workspace that it names, directly or through
    others. Functions reached as attributes of objects are not followed: frames are a limitation.
    """
    pending = [(file.path, start, end)]
    seen = set(pending)
    while pending:
        path, start, end = pending.pop()
        for occurrence in context.bindings.occurrences_in_file(path):
            if not start <= occurrence.start_offset < end:
                continue
            if occurrence.symbol.kind is SymbolKind.ATTRIBUTE:
                if occurrence.source_name == "f_locals":
                    return occurrence
                continue
            origins = context.bindings.possible_origins_of(occurrence.symbol)
            for binding in [
                binding
                for origin in origins
                for binding in context.bindings.binding_occurrences_of(origin)
            ]:
                if binding.role is not OccurrenceRole.DEFINITION:
                    continue
                defining_file = context.file(binding.file)
                place = (
                    binding.file,
                    defining_file.start_offset(binding.node),
                    defining_file.end_offset(binding.node),
                )
                if place not in seen:
                    seen.add(place)
                    pending.append(place)
    return None


def _is_called_with_the_result_discarded(
    context: AnalyzedWorkspace, occurrence: Occurrence
) -> bool:
    """`compile(...)` as a whole statement: the code object is dropped, so it can never run."""
    file = context.file(occurrence.file)
    call = context.parents.of(file, occurrence.node)
    if not (isinstance(call, ast.Call) and call.func is occurrence.node):
        return False
    return isinstance(context.parents.of(file, call), ast.Expr)


def _is_builtins_namespace(
    context: AnalyzedWorkspace, attribute_occurrence: Occurrence
) -> bool:
    """True for `builtins.x` (the module, however imported) and for `__builtins__.x`."""
    base = attribute_occurrence.node.value
    if not isinstance(base, ast.Name):
        return False
    if base.id == "__builtins__":
        return True
    return _is_attribute_of_module(context, attribute_occurrence, "builtins")


def _frame_introspections(
    context: AnalyzedWorkspace, includes_module_globals: bool
) -> Iterator[tuple[SourceFile, ast.AST, str]]:
    """Frames expose locals (of callers too, through `f_back`) and globals by spelling.

    Yields each attribute or string that names such an attribute, with the attribute.
    """
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            for attribute in attribute_names_spelled_by(node):
                if attribute in _FRAME_ATTRIBUTES_REACHING_ANY_LOCALS or (
                    includes_module_globals
                    and attribute in _FRAME_ATTRIBUTES_REACHING_GLOBALS
                ):
                    yield file, node, attribute
                    break


def _dynamic_builtin_may_use(
    context: AnalyzedWorkspace,
    builtin_name: str,
    call_site: Occurrence,
    symbols: list[Symbol],
) -> bool:
    call_scope_path = call_site.scope.path
    file = context.file(call_site.file)
    if builtin_name not in ("compile", "globals") and not is_called_directly(
        context, call_site
    ):
        return True  # `e = eval`: it sees the variables of whatever code calls it, which can be anywhere
    for symbol in symbols:
        if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
            # Code run by eval or exec can import any module and read or write its globals.
            if symbol.is_module_global:
                return True
            if (
                symbol.module == file.module_key
                and call_scope_path[: len(symbol.scope)] == symbol.scope
            ):
                return True
        elif symbol.module != file.module_key:
            continue
        elif builtin_name == "globals":
            if symbol.is_module_global:
                return True
        elif builtin_name in _LOCALS_BUILTINS:
            if _locals_of_scope_include(context, call_site, symbol):
                return True
    return False


def _locals_of_scope_include(
    context: AnalyzedWorkspace, call_site: Occurrence, symbol: Symbol
) -> bool:
    """`locals()` lists the variables of the function that it runs in: its own, those of comprehensions inlined in it,
    and the free variables that it (or a function nested in it) reads from the enclosing function.
    """
    call_path = call_site.scope.path
    scope = call_site.scope
    while scope.kind is ScopeKind.COMPREHENSION and scope.parent is not None:
        scope = scope.parent
    function_path = scope.path
    if symbol.scope in (call_path, function_path):
        return True
    if function_path[: len(symbol.scope)] == symbol.scope and len(symbol.scope) < len(
        function_path
    ):
        return any(
            occurrence.scope.path[: len(function_path)] == function_path
            for occurrence in context.bindings.occurrences_of(symbol)
        )
    return False


def _find_name_strings_given_to_the_runtime(
    context: AnalyzedWorkspace,
    global_symbols: list[Symbol],
    new_name: str | None = None,
) -> Iterator[tuple[DynamicAccess, str, Location | None]]:
    names = {symbol.name for symbol in global_symbols}
    if new_name is not None:
        names.add(new_name)
    for file in context.workspace.files.values():
        module = context.bindings.module_of_file(file.path)
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in _GETATTR_FAMILY
            ):
                for argument in node.args[1:2]:
                    if (
                        isinstance(argument, ast.Constant)
                        and argument.value in names
                        and not _is_workspace_class_name(context, module, node.args[0])
                    ):
                        description = (
                            f"{node.func.id}(..., {argument.value!r}) in {file.path}"
                        )
                        yield (
                            DynamicAccess.GETATTR,
                            description,
                            file.location_of_node(node),
                        )
            if (
                isinstance(node, ast.Attribute)
                and node.attr == "__dict__"
                and _is_module_name(context, module, node.value)
            ):
                yield (
                    DynamicAccess.NAMESPACE_DICT,
                    f"the __dict__ of a module in {file.path}",
                    file.location_of_node(node),
                )
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if _imports_the_namespace_of_a_module(module, alias):
                        yield (
                            DynamicAccess.NAMESPACE_DICT,
                            f"an import of {alias.name} from a module in {file.path}",
                            file.location_of_node(alias),
                        )
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in ("vars", "dir")
                and len(node.args) == 1
                and _is_module_name(context, module, node.args[0])
            ):
                yield (
                    DynamicAccess.NAMESPACE_DICT,
                    f"vars() of a module in {file.path}",
                    file.location_of_node(node),
                )


def _imports_the_namespace_of_a_module(module, alias: ast.alias) -> bool:
    """`from lib import __dict__`, `__setattr__`, and the like, as `lib.__dict__` is."""
    if not is_dunder_name(alias.name):
        return False
    return any(
        occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME
        and occurrence.symbol.kind in (SymbolKind.BINDING, SymbolKind.UNRESOLVED_NAME)
        and reading_it_lets_the_module_escape(
            alias.name, occurrence.symbol.kind is SymbolKind.BINDING
        )
        for occurrence in module.occurrences_of_node(alias)
    )


def _is_workspace_class_name(context: AnalyzedWorkspace, module, node: ast.AST) -> bool:
    """True for a name that is bound only by `class` statements: attributes of a class are not module globals."""
    if not isinstance(node, ast.Name):
        return False
    for occurrence in module.occurrences_of_node(node):
        definitions = context.bindings.binding_occurrences_of(
            context.bindings.origin_of(occurrence.symbol)
        )
        if definitions and all(
            d.role is OccurrenceRole.DEFINITION and isinstance(d.node, ast.ClassDef)
            for d in definitions
        ):
            return True
    return False


def _is_module_name(context: AnalyzedWorkspace, module, node: ast.AST) -> bool:
    if not isinstance(node, ast.Name):
        return False
    for occurrence in module.occurrences_of_node(node):
        origins = context.bindings.possible_origins_of(occurrence.symbol)
        if any(
            o.kind in (SymbolKind.MODULE, SymbolKind.EXTERNAL) and o.name == ""
            for o in origins
        ):
            return True
    return False


def find_uses_of_the_spelling_outside_the_binding_model(
    context: AnalyzedWorkspace, name: str
) -> Iterator[tuple[str, Location]]:
    """Attributes and whole strings spelled `name`: a module object passed around, or `__all__`, may mean a global by them.

    Attributes that the binding model resolves to a module's member are not included.
    """
    looking = type_or_pattern_looking_for(context, {name})
    if looking is not None:
        yield looking
    meanings = context.bindings.meanings
    for occurrence in context.bindings.occurrences:
        if occurrence.source_name != name or isinstance(occurrence.node, ast.Name):
            continue
        is_given_by_getattr = occurrence.symbol.kind is SymbolKind.UNRESOLVED_NAME and (
            meanings.of_symbol(occurrence.symbol).possible == {occurrence.symbol}
        )
        if occurrence.symbol.kind is SymbolKind.ATTRIBUTE or is_given_by_getattr:
            file = context.file(occurrence.file)
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield f"an attribute .{name} in {file.path}", location
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value == name or spells_in_a_format_field(node.value, {name}):
                    yield (
                        f"the string {node.value!r} in {file.path}",
                        file.location_of_node(node),
                    )
            elif (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", getattr(node.func, "attr", None))
                in _FUNCTIONS_TAKING_PATHS
            ):
                for argument in node.args:
                    if (
                        isinstance(argument, ast.Constant)
                        and name in str(argument.value).split(".")[1:]
                    ):
                        yield (
                            f"the string {argument.value!r} in {file.path}",
                            file.location_of_node(argument),
                        )
            elif (
                isinstance(node, ast.Call)
                and getattr(node.func, "attr", None) in _FUNCTIONS_REPLACING_KEYWORDS
            ):
                for keyword in node.keywords:
                    if keyword.arg == name:
                        yield (
                            f"the keyword {name}= in {file.path}",
                            file.location_of_node(keyword),
                        )


_FUNCTIONS_TAKING_PATHS = {"attrgetter"}
_FUNCTIONS_REPLACING_KEYWORDS = {"multiple"}
"""`mock.patch.multiple(module, describe=...)`"""


def spells_in_a_format_field(text: str, names: Iterable[str]) -> bool:
    """`"{0.total}"`, `"{.total}"`, and `"{order.total:>8}"`, for str.format."""
    if "{" not in text:
        return False
    return (
        re.search(
            r"\{[^{}]*\.(?:" + "|".join(map(re.escape, sorted(names))) + r")\b", text
        )
        is not None
    )
