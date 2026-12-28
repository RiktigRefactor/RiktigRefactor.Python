"""Finds code that may use a name by its spelling at run time, which no refactoring can follow."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from riktigrefactor import newer_syntax
from riktigrefactor.frames_of_python import reads_of_variables, uses_of_frames
from riktigrefactor.module_attributes import reading_it_lets_the_module_escape
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    ModuleBindings,
    Occurrence,
    OccurrenceRole,
    ScopeKind,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    attribute_names_spelled_by,
    is_dunder_name,
)
from riktigrefactor.standard_library import STANDARD_LIBRARY_MODULES
from riktigrefactor.star_imports import (
    globals_given_by_star_imports,
    is_of_one_module_of_the_workspace,
)
from riktigrefactor.workspace import SourceFile, Workspace

_SCOPE_BASED_DYNAMIC_BUILTINS = {"eval", "exec", "compile"}
_LOCALS_BUILTINS = {"locals", "vars", "dir"}
_DYNAMIC_BUILTIN_NAMES = _SCOPE_BASED_DYNAMIC_BUILTINS | _LOCALS_BUILTINS | {"globals"}
_FRAME_ATTRIBUTES_REACHING_ANY_LOCALS = {"f_locals"}
"""Other attributes, such as `f_back`, give frames, but not their variables."""
_FRAME_ATTRIBUTES_REACHING_GLOBALS = {"f_globals", "__globals__"}
_GETATTR_FAMILY = {"getattr", "setattr", "delattr", "hasattr"}
_ATTRIBUTES_LISTING_A_NAMESPACE = frozenset({"__dict__", "__globals__", "f_globals"})
_FUNCTIONS_GIVING_THE_MEMBERS = {"getmembers", "getmembers_static"}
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
        return self._in_file(file).get(id(node))

    def existing_parent_of(self, file: SourceFile, node: ast.AST) -> ast.AST:
        """For a node in the file's syntax tree other than the module, each of which has a parent."""
        return self._in_file(file)[id(node)]

    def _in_file(self, file: SourceFile) -> dict[int, ast.AST]:
        parents = self._by_file.get(file.path)
        if parents is None:
            parents = {}
            for parent in ast.walk(file.tree):
                for child in ast.iter_child_nodes(parent):
                    parents[id(child)] = parent
            self._by_file[file.path] = parents
        return parents


@dataclass
class AnalyzedWorkspace:
    workspace: Workspace
    bindings: WorkspaceBindings
    parents: _Parents = field(default_factory=_Parents)
    cache: dict[object, Any] = field(default_factory=dict)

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
    context: AnalyzedWorkspace,
    symbols: Iterable[Symbol],
    new_name: str | None = None,
    *,
    follows_star_imports: bool = False,
    also_when_only_seen: bool = False,
) -> Iterator[tuple[DynamicAccess, str, Location | None]]:
    """Yields the kind, a description, and the location of each code that may use one of the symbols by its spelling.

    `new_name` is also looked for in the strings that are given to the runtime: after the rename, those would
    find something else. Without it, the names that other modules import the symbols by count too.
    `follows_star_imports` is for a caller that finds every use of the symbols through the binding model, and keeps their
    names: then a star import of a module of the workspace hides none of them.
    `also_when_only_seen` is for a caller that takes the globals away for a while, which any code that lists a namespace,
    runs other code, or gets a frame can see without spelling their names.
    """
    symbols = [_as_a_global(symbol) for symbol in symbols]
    if new_name is None:
        symbols += _other_globals_that_may_be(context, symbols)
    global_symbols = [symbol for symbol in symbols if symbol.is_module_global]
    spellings = {symbol.name for symbol in global_symbols} | (
        set() if new_name is None else {new_name}
    )
    global_modules = {symbol.module for symbol in global_symbols}
    for use in context.bindings.dynamic_name_uses():
        file = context.file(use.file)
        if use.kind == "star-import":
            if follows_star_imports and is_of_one_module_of_the_workspace(
                context.bindings, use
            ):
                continue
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
        runs_code = builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS
        if (
            also_when_only_seen and runs_code and global_symbols
        ) or _dynamic_builtin_may_use(
            context, builtin_name, occurrence, symbols, new_name
        ):
            file = context.file(occurrence.file)
            is_listing = not runs_code and len(global_symbols) == len(symbols)
            if (
                not also_when_only_seen
                and is_listing
                and _uses_no_member_named(
                    context, file, _call_of(context, file, occurrence.node), spellings
                )
            ):
                continue
            access = access_of_builtin(context, builtin_name, occurrence)
            yield (
                access,
                f"a use of {builtin_name} in {occurrence.file}",
                file.location_of_offsets(
                    occurrence.start_offset, occurrence.end_offset
                ),
            )
    for file, node, attribute in _frame_introspections(context, bool(global_symbols)):
        if (
            not also_when_only_seen and attribute in _FRAME_ATTRIBUTES_REACHING_GLOBALS
        ) and _uses_no_member_named(context, file, node, spellings):
            continue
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
        find_frames = uses_of_frames if also_when_only_seen else reads_of_variables
        for file, node, written in find_frames(context):
            description = f"{written} in {file.path}, which can read the variables of a frame or of a closure,"
            yield DynamicAccess.FRAMES, description, file.location_of_node(node)
    if global_symbols:
        yield from _find_name_strings_given_to_the_runtime(
            context,
            global_symbols,
            {symbol.module for symbol in symbols if not symbol.scope},
            new_name,
            also_when_only_seen=also_when_only_seen,
        )
        for description, location in _find_replacements_of_module(
            context, global_modules
        ):
            yield DynamicAccess.IMPORT_MODULE, description, location
        is_reachable_by_name = any(
            module_object_by_name_may_reach(context, name) for name in spellings
        )
        for occurrence in sys_modules_reads(context):
            file = context.file(occurrence.file)
            is_only_a_lookup = not also_when_only_seen and not is_reachable_by_name
            if is_only_a_lookup and _only_looks_modules_up(
                context, file, occurrence.node
            ):
                continue
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield (
                DynamicAccess.SYS_MODULES,
                f"a use of sys.modules in {file.path}",
                location,
            )
        for occurrence in _attributes_of_what_may_be_a_module(
            context, global_modules, spellings
        ):
            file = context.file(occurrence.file)
            description = f"{file.text_of(occurrence.node)} in {file.path}, which may or may not be a name of the module,"
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            yield DynamicAccess.IMPORT_MODULE, description, location
        for description, location in find_module_objects_used_as_values(
            context, global_modules, spellings
        ):
            yield DynamicAccess.IMPORT_MODULE, description, location
        if not is_reachable_by_name:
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


def _as_a_global(symbol: Symbol) -> Symbol:
    """A name that a star import gives a module is in its namespace as a global is, so `globals()` there has it."""
    if symbol.kind is SymbolKind.UNRESOLVED_NAME:
        return Symbol(SymbolKind.BINDING, symbol.module, (), symbol.name)
    return symbol


def _other_globals_that_may_be(
    context: AnalyzedWorkspace, symbols: list[Symbol]
) -> list[Symbol]:
    """`f` of a module with `from lib import f`, which `globals()["f"]` there gives."""
    found: dict[Symbol, None] = {}
    for symbol in symbols:
        if symbol.is_module_global:
            for occurrence in context.bindings.occurrences_with_origin(symbol):
                for other in (occurrence.symbol, *occurrence.alternatives):
                    if other.is_module_global and other not in symbols:
                        found[other] = None
            for other in globals_given_by_star_imports(context.bindings, symbol):
                found[other] = None
    return list(found)


def _reads_of_computed_members(
    context: AnalyzedWorkspace, modules: set[str]
) -> Iterator[tuple[SourceFile, ast.Call]]:
    """`getattr(lib, name)` on one of the modules, with a name that the code does not spell there."""
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in _GETATTR_FAMILY
                and len(node.args) > 1
                and not isinstance(node.args[1], ast.Constant)
                and _may_be_one_of_the_modules(context, file, node.args[0], modules)
            ):
                yield file, node


def _call_of(context: AnalyzedWorkspace, file: SourceFile, node: ast.AST) -> ast.AST:
    parent = context.parents.of(file, node)
    return parent if isinstance(parent, ast.Call) and parent.func is node else node


_BUILTINS_LISTING_THE_NAMES = {"frozenset", "list", "set", "sorted", "tuple"}
_METHODS_USING_ONE_MEMBER = {"__contains__", "__getitem__", "get", "pop", "setdefault"}


def _uses_no_member_named(
    context: AnalyzedWorkspace, file: SourceFile, namespace: ast.AST, names: set[str]
) -> bool:
    """Whether a namespace, such as `globals()` or `lib.__dict__`, or the list of names that `dir()` gives, is used only
    to list names, or for a member with another name that the code spells: `sorted(globals())` or `globals()["OTHER"]`.
    That a listing of names changes is a limitation (see docs/limitations.md).
    """
    if isinstance(namespace, ast.Call) and _is_call_of_a_builtin(
        context, file, namespace, {"dir"}
    ):
        return _no_code_looks_for(context, names)
    parent = context.parents.of(file, namespace)
    if isinstance(parent, ast.Expr):
        return True
    if isinstance(parent, (ast.For, ast.comprehension)):
        return parent.iter is namespace and _no_code_looks_for(context, names)
    if isinstance(parent, ast.Subscript) and parent.value is namespace:
        return _is_another_name(parent.slice, names)
    if isinstance(parent, ast.Compare):
        return (
            len(parent.ops) == 1
            and isinstance(parent.ops[0], (ast.In, ast.NotIn))
            and parent.comparators[0] is namespace
            and _is_another_name(parent.left, names)
        )
    if isinstance(parent, ast.Call):
        return (
            parent.args == [namespace]
            and not parent.keywords
            and _is_call_of_a_builtin(
                context, file, parent, _BUILTINS_LISTING_THE_NAMES | {"len"}
            )
            and _no_code_looks_for(context, names)
        )
    if isinstance(parent, ast.Attribute):
        call = context.parents.of(file, parent)
        if not isinstance(call, ast.Call) or call.func is not parent:
            return False
        if parent.attr == "keys":
            return _uses_no_member_named(context, file, call, names)
        return (
            parent.attr in _METHODS_USING_ONE_MEMBER
            and bool(call.args)
            and _is_another_name(call.args[0], names)
        )
    return False


def _is_call_of_a_builtin(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call, names: set[str]
) -> bool:
    symbol = context.bindings.meanings.of_expression(file, call.func).certain
    return (
        symbol is not None
        and symbol.kind is SymbolKind.BUILTIN
        and symbol.name in names
    )


def _no_code_looks_for(context: AnalyzedWorkspace, names: set[str]) -> bool:
    """No string or attribute that the binding model does not follow is one of the names, so code can find one of them in
    a list of names only by computing it.
    """
    key = ("no-code-looks-for", frozenset(names))
    if key not in context.cache:
        context.cache[key] = not any(
            _is_spelled_outside_the_binding_model_and_dunder_all(context, name)
            for name in names
        )
    return context.cache[key]


def _is_another_name(node: ast.AST, names: set[str]) -> bool:
    return isinstance(node, ast.Constant) and node.value not in names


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

    It is taken to do so only where the workspace spells the name, as an attribute or a string, or may take the members of
    a module from its namespace without their names (see docs/limitations.md for names computed at run time).
    """
    if (
        next(find_uses_of_the_spelling_outside_the_binding_model(context, name), None)
        is not None
    ):
        return True
    return _some_module_namespace_may_give(context, name)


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
                        and isinstance(parent, ast.Call)
                        and getattr(parent.func, "id", "") == "isinstance"
                    )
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
            if _import_names_one_of(context, file, occurrence.import_node, modules):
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
    about_dunder_all = {
        file.location_of_node(node)
        for file in context.workspace.files.values()
        for node in _strings_about_dunder_all(file)
    }
    return any(
        location not in about_dunder_all
        for _, location in find_uses_of_the_spelling_outside_the_binding_model(
            context, name
        )
    )


def _strings_about_dunder_all(file: SourceFile) -> Iterator[ast.Constant]:
    for statement in ast.walk(file.tree):
        if not isinstance(
            statement, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Assert)
        ):
            continue
        nodes = list(ast.walk(statement))
        if any(
            "__all__" in (getattr(node, "id", None), getattr(node, "attr", None))
            for node in nodes
        ):
            yield from (node for node in nodes if isinstance(node, ast.Constant))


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


def _some_module_namespace_may_give(context: AnalyzedWorkspace, name: str) -> bool:
    """`m.__dict__`, `vars(m)`, `inspect.getmembers(m)`, and the like, unless `m` cannot be a module, or only the names in
    it, or a member that is spelled, are used.
    """
    key = ("module-namespace-may-give", name)
    if key not in context.cache:
        context.cache[key] = any(
            _may_be_a_namespace_giving(context, file, node, name)
            for file in context.workspace.files.values()
            for node in ast.walk(file.tree)
        )
    return context.cache[key]


def _may_be_a_namespace_giving(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, name: str
) -> bool:
    if isinstance(node, ast.Constant):
        return not _ATTRIBUTES_LISTING_A_NAMESPACE.isdisjoint(
            attribute_names_spelled_by(node)
        )
    if isinstance(node, ast.Attribute) and node.attr in _ATTRIBUTES_LISTING_A_NAMESPACE:
        return not _cannot_be_a_module(
            context, file, node.value
        ) and not _uses_no_member_named(context, file, node, {name})
    function = getattr(node, "id", getattr(node, "attr", None))
    if function not in _FUNCTIONS_LISTING_A_NAMESPACE:
        return False
    call = _call_of(context, file, node)
    if not isinstance(call, ast.Call):
        return True
    if call.args and _cannot_be_a_module(context, file, call.args[0]):
        return False
    return not _uses_no_member_named(context, file, call, {name})


def _cannot_be_a_module(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    """`self` and `cls` of a method, `type(x)`, and `x.__class__`."""
    if isinstance(node, ast.Attribute):
        return node.attr == "__class__"
    if isinstance(node, ast.Call):
        return _is_call_of_a_builtin(context, file, node, {"type", "super"})
    if not isinstance(node, ast.Name):
        return False
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(node)
    if len(occurrences) != 1:
        return False
    bindings = context.bindings.binding_occurrences_of(occurrences[0].symbol)
    if len(bindings) != 1 or bindings[0].role is not OccurrenceRole.PARAMETER:
        return False
    method = bindings[0].scope.node
    if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) or not (
        isinstance(context.parents.of(file, method), ast.ClassDef)
    ):
        return False
    positional = [*method.args.posonlyargs, *method.args.args]
    is_static = any(
        getattr(decorator, "id", getattr(decorator, "attr", None)) == "staticmethod"
        for decorator in method.decorator_list
    )
    return positional[:1] == [bindings[0].node] and not is_static


def runpy_reads(context: AnalyzedWorkspace) -> Iterator[Occurrence]:
    """Every read of `runpy.run_path` and `runpy.run_module`: they return the globals of the code that they run, which
    the program can go through and call without spelling a name.
    """
    for function in ("run_path", "run_module"):
        yield from _reads_of_module_member(context, "runpy", function)


def sys_modules_reads(context: AnalyzedWorkspace) -> Iterator[Occurrence]:
    """Every read of `sys.modules`, however imported: a module object taken from it can reach any global by its name."""
    return _reads_of_module_member(context, "sys", "modules")


def _only_looks_modules_up(
    context: AnalyzedWorkspace, file: SourceFile, modules: ast.AST
) -> bool:
    """`sys.modules[name]`, `sys.modules.get(name)`, `name in sys.modules`, or deleting an entry. Setting an entry, which
    can put another object in the place of a module, and passing the dict on do not count.
    """
    parent = context.parents.of(file, modules)
    if isinstance(parent, ast.Subscript) and parent.value is modules:
        return not isinstance(parent.ctx, ast.Store)
    if isinstance(parent, ast.Compare):
        return all(isinstance(op, (ast.In, ast.NotIn)) for op in parent.ops)
    if isinstance(parent, ast.Attribute):
        call = context.parents.of(file, parent)
        return (
            isinstance(call, ast.Call)
            and call.func is parent
            and parent.attr in {"__contains__", "__getitem__", "get", "keys", "pop"}
        )
    return False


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
    base = attribute_occurrence.attribute_node.value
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
    """Every read of eval, exec, compile, globals, locals, vars, or dir (`vars()` and `dir()` without arguments only), however spelled.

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
        if name in ("dir", "vars"):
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
    base = attribute_occurrence.attribute_node.value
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
    new_name: str | None = None,
) -> bool:
    call_scope_path = call_site.scope.path
    file = context.file(call_site.file)
    if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
        words = _words_of_the_literal_code(context, file, call_site.node)
        if words is not None and _WORDS_OF_CODE_THAT_FINDS_NAMES.isdisjoint(words):
            names = {symbol.name for symbol in symbols} | {new_name}
            if names.isdisjoint(words):
                return False
    if builtin_name not in ("compile", "globals") and not is_called_directly(
        context, call_site
    ):
        return True  # `e = eval`: it sees the variables of whatever code calls it, which can be anywhere
    for symbol in symbols:
        if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
            if symbol.is_module_global and _code_run_from(context, file).may_use(
                symbol
            ):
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


_WORDS_OF_CODE_THAT_FINDS_NAMES = {
    "__builtins__", "__dict__", "__getattribute__", "__globals__", "__import__", "attrgetter", "builtins", "compile", "dir",
    "eval", "exec", "f_globals", "import", "f_locals", "getattr", "getmembers", "globals", "importlib", "inspect", "locals", "pkgutil",
    "runpy", "setattr", "delattr", "sys", "vars",
}  # fmt: skip


def _words_of_the_literal_code(
    context: AnalyzedWorkspace, file: SourceFile, function: ast.AST
) -> frozenset[str] | None:
    """The words of the code that `exec("...")` gets when it is one string literal."""
    call = context.parents.of(file, function)
    if not (isinstance(call, ast.Call) and call.func is function and call.args):
        return None
    code = call.args[0]
    if not (isinstance(code, ast.Constant) and isinstance(code.value, str)):
        return None
    return words_in_text(code.value)


def code_that_is_run_may_use(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    """Whether code given to `eval` or `exec` may use, or set, the module global."""
    return any(
        name in _SCOPE_BASED_DYNAMIC_BUILTINS
        and _dynamic_builtin_may_use(context, name, occurrence, [symbol])
        for name, occurrence in _dynamic_builtin_reads(context)
    )


def _code_run_from(context: AnalyzedWorkspace, file: SourceFile) -> _CodeRunFrom:
    key = ("code-run-from", file.path)
    if key not in context.cache:
        context.cache[key] = _CodeRunFrom(context, file)
    return context.cache[key]


class _CodeRunFrom:
    """What code that a file gives to `eval` or `exec` may use of the globals of modules.

    Code can import any module, but it must spell the global that it uses. So a global is safe when the file does not see
    it, and neither a string of the workspace, nor a file with a name that no file binds, which `exec` may run in another
    namespace, spells it. Code that the program reads from elsewhere, or puts together from parts of names, is a
    limitation.
    """

    def __init__(self, context: AnalyzedWorkspace, file: SourceFile) -> None:
        self.context = context
        self.file = file
        self.sees = {
            origin
            for occurrence in context.bindings.occurrences_in_file(file.path)
            for symbol in (occurrence.symbol, *occurrence.alternatives)
            for origin in (symbol, *context.bindings.possible_origins_of(symbol))
        }
        self.modules_seen = {
            origin.module for origin in self.sees if origin.kind is SymbolKind.MODULE
        } | {file.module_key}
        for use in context.bindings.module_of_file(file.path).dynamic_name_uses:
            if use.kind == "star-import":
                self.modules_seen |= context.bindings.modules_of_star_import(use)

    def may_use(self, symbol: Symbol) -> bool:
        return (
            symbol in self.sees
            or symbol.module in self.modules_seen
            or code_in_a_string_may_spell(self.context, symbol.name)
        )


def code_in_a_string_may_spell(context: AnalyzedWorkspace, name: str) -> bool:
    """A string has the name as a word, or code reads the name where nothing binds it, as in a file that `exec` runs in
    another namespace, or reads an attribute with the name on an unknown object. A string that is a whole statement, such
    as a docstring, and one of `__all__` do not count.
    """
    names = context.workspace.analysis_cache.get("names-that-strings-may-spell")
    if names is None:
        names = _names_that_strings_may_spell(context)
        context.workspace.analysis_cache["names-that-strings-may-spell"] = names
    return name in names


def _names_that_strings_may_spell(context: AnalyzedWorkspace) -> set[str]:
    names = {
        occurrence.symbol.name
        for occurrence in context.bindings.occurrences
        if occurrence.symbol.kind
        in (
            SymbolKind.ATTRIBUTE,
            SymbolKind.UNRESOLVED_NAME,
            SymbolKind.KEYWORD_OF_UNKNOWN_CALLEE,
        )
    }
    for file in context.workspace.files.values():
        about_dunder_all = {id(node) for node in _strings_about_dunder_all(file)}
        for node in ast.walk(file.tree):
            if isinstance(node, newer_syntax.MatchClass):
                names.update(node.kwd_attrs)
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, (str, bytes))
                and id(node) not in about_dunder_all
                and not isinstance(context.parents.of(file, node), ast.Expr)
            ):
                text = node.value
                if isinstance(text, bytes):
                    text = text.decode("latin-1")
                names |= words_in_text(text)
    for script in context.workspace.scripts.values():
        names |= words_in_text(script)
    return names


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
    modules: set[str],
    new_name: str | None = None,
    *,
    also_when_only_seen: bool = False,
) -> Iterator[tuple[DynamicAccess, str, Location | None]]:
    """`modules` are those that have one of the names, also from a star import."""
    computed_reads = list(_reads_of_computed_members(context, modules))
    if new_name is None:
        for file, computed_read in computed_reads:
            yield (
                DynamicAccess.GETATTR,
                f"{file.text_of(computed_read)} in {file.path}, which computes the name of a member,",
                file.location_of_node(computed_read),
            )
    a_listing_counts = also_when_only_seen or bool(computed_reads)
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
                and _may_be_one_of_the_modules(context, file, node.value, modules)
                and (
                    a_listing_counts
                    or not _uses_no_member_named(context, file, node, names)
                )
            ):
                yield (
                    DynamicAccess.NAMESPACE_DICT,
                    f"the __dict__ of a module in {file.path}",
                    file.location_of_node(node),
                )
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", getattr(node.func, "attr", None))
                in _FUNCTIONS_GIVING_THE_MEMBERS
                and node.args
                and _may_be_one_of_the_modules(context, file, node.args[0], modules)
            ):
                yield (
                    DynamicAccess.NAMESPACE_DICT,
                    f"the members of a module in {file.path}",
                    file.location_of_node(node),
                )
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == "__dir__" and _no_code_looks_for(context, names):
                        continue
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
                and _may_be_one_of_the_modules(context, file, node.args[0], modules)
                and (
                    a_listing_counts
                    or not _uses_no_member_named(context, file, node, names)
                )
            ):
                yield (
                    DynamicAccess.NAMESPACE_DICT,
                    f"vars() of a module in {file.path}",
                    file.location_of_node(node),
                )


def _imports_the_namespace_of_a_module(
    module: ModuleBindings, alias: ast.alias
) -> bool:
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


def import_of_the_namespace_of(
    context: AnalyzedWorkspace, module: str
) -> Location | None:
    """`from lib import __dict__`, `__setattr__`, and the like, for the module: code imports them only to read or set
    members by names that it computes. `__dir__` only lists the names.
    """
    for file in context.workspace.files.values():
        names = context.bindings.module_of_file(file.path)
        for node in ast.walk(file.tree):
            if not isinstance(node, ast.alias) or node.name == "__dir__":
                continue
            if _imports_the_namespace_of_a_module(names, node) and any(
                occurrence.symbol.module == module
                for occurrence in names.occurrences_of_node(node)
            ):
                return file.location_of_node(node)
    return None


def _is_workspace_class_name(
    context: AnalyzedWorkspace, module: ModuleBindings, node: ast.AST
) -> bool:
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


_STANDARD_MODULES_THAT_GIVE_OTHERS = {
    "__main__", "builtins", "gc", "importlib", "inspect", "pkgutil", "pydoc", "runpy", "sys", "unittest",
}  # fmt: skip


def _is_a_module_that_gives_no_other(module: str) -> bool:
    """A module of the standard library, such as `operator`, whose members lead to no global of the workspace."""
    top = module.partition(".")[0]
    return (
        top in STANDARD_LIBRARY_MODULES
        and top not in _STANDARD_MODULES_THAT_GIVE_OTHERS
    )


def _may_be_one_of_the_modules(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.expr, modules: set[str]
) -> bool:
    """Whether the name or dotted path may be one of the modules, or an unknown module that may lead to them."""
    return any(
        symbol.name == ""
        and (
            symbol.module in modules
            if symbol.kind is SymbolKind.MODULE
            else symbol.kind is SymbolKind.EXTERNAL
            and not _is_a_module_that_gives_no_other(symbol.module)
        )
        for symbol in context.bindings.meanings.of_expression(file, node).possible
    )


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
            if isinstance(node, newer_syntax.MatchClass) and name in node.kwd_attrs:
                yield (
                    f"the class pattern in {file.path} that reads .{name}",
                    file.location_of_node(node),
                )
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
