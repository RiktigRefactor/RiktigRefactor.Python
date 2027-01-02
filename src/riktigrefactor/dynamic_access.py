"""Finds code that may use a name by its spelling at run time, which no refactoring can follow."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from riktigrefactor import newer_syntax
from riktigrefactor.frames_of_python import reads_of_variables, uses_of_frames
from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.protocol import DynamicAccess, Location
from riktigrefactor.semantics import (
    ModuleBindings,
    Occurrence,
    OccurrenceRole,
    Scope,
    ScopeKind,
    Symbol,
    SymbolKind,
    WorkspaceBindings,
    attribute_names_spelled_by,
    is_dunder_name,
)
from riktigrefactor.star_imports import (
    globals_given_by_star_imports,
    is_of_one_module_of_the_workspace,
)
from riktigrefactor.target_python import Target
from riktigrefactor.uses_of_paths import SuspectPaths, Use
from riktigrefactor.workspace import SourceFile, Workspace

_SCOPE_BASED_DYNAMIC_BUILTINS = {"eval", "exec", "compile"}
_LOCALS_BUILTINS = {"locals", "vars", "dir"}
_DYNAMIC_BUILTIN_NAMES = _SCOPE_BASED_DYNAMIC_BUILTINS | _LOCALS_BUILTINS | {"globals"}
_FRAME_ATTRIBUTES_REACHING_ANY_LOCALS = {"f_locals"}
"""Other attributes, such as `f_back`, give frames, but not their variables."""
_FRAME_ATTRIBUTES_REACHING_GLOBALS = {"f_globals", "__globals__"}
_GETATTR_FAMILY = {"getattr", "setattr", "delattr", "hasattr"}
_DYNAMIC_BUILTINS = SuspectPaths(
    *(f"builtins.{name}" for name in _DYNAMIC_BUILTIN_NAMES)
)
_FUNCTIONS_TAKING_THE_NAME_OF_A_MEMBER = SuspectPaths(
    *(f"builtins.{name}" for name in _GETATTR_FAMILY)
)
_ATTRIBUTES_LISTING_A_NAMESPACE = frozenset({"__dict__", "__globals__", "f_globals"})
_FUNCTIONS_GIVING_THE_MEMBERS = SuspectPaths(
    "inspect.getmembers",
    "inspect.getmembers_static",
    "*.getmembers",
    "*.getmembers_static",
)
_BUILTINS_LISTING_A_NAMESPACE = SuspectPaths("builtins.dir", "builtins.vars")
_FUNCTIONS_MAKING_A_MODULE = {
    "exec_module", "importfile", "load_module", "load_source", "locate", "module_from_spec", "safeimport", "spec_from_file_location",
    "spec_from_loader", "run_module", "run_path",
}  # fmt: skip
"""Of importlib.util, of loaders, of pydoc, and of runpy; they are known by these names alone, on any object."""
_FUNCTIONS_RETURNING_A_MODULE = SuspectPaths(
    "builtins.__import__",
    "importlib.__import__",
    "importlib.import_module",
    "importlib.reload",
    "inspect.getmodule",
    "pkgutil.resolve_name",
    "runpy.run_module",
    "runpy.run_path",
)
_FUNCTIONS_OF_RUNPY = SuspectPaths("runpy.run_module", "runpy.run_path")
_MODULES_BY_NAME = SuspectPaths("sys.modules")
_SUPER = SuspectPaths("builtins.super")
_STATIC_METHODS = SuspectPaths("abc.abstractstaticmethod", "builtins.staticmethod")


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
    for dynamic_use in context.bindings.dynamic_name_uses():
        file = context.file(dynamic_use.file)
        if dynamic_use.kind == "star-import":
            if follows_star_imports and is_of_one_module_of_the_workspace(
                context.bindings, dynamic_use
            ):
                continue
            if global_symbols and (
                file.module_key in global_modules
                or not global_modules.isdisjoint(
                    context.bindings.modules_of_star_import(dynamic_use)
                )
            ):
                yield (
                    DynamicAccess.STAR_IMPORT,
                    f"a `from {dynamic_use.detail} import *` in {dynamic_use.file}",
                    file.location_of_offsets(
                        dynamic_use.start_offset, dynamic_use.end_offset
                    ),
                )
    for builtin_name, use in uses_of_dynamic_builtins(context):
        runs_code = builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS
        if (
            also_when_only_seen and runs_code and global_symbols
        ) or _dynamic_builtin_may_use(context, builtin_name, use, symbols, new_name):
            is_listing = not runs_code and len(global_symbols) == len(symbols)
            if (
                not also_when_only_seen
                and is_listing
                and use.call is not None
                and _uses_no_member_named(context, use.file, use.call, spellings)
            ):
                continue
            yield (
                access_of_builtin(builtin_name, use),
                f"a use of {use.description} in {use.file.path}",
                use.location,
            )
    names_of_locals = (
        {symbol.name for symbol in symbols} | spellings
        if symbols and all(map(_is_of_a_function, symbols)) and not also_when_only_seen
        else None
    )
    for file, node, attribute in _frame_introspections(context, bool(global_symbols)):
        if names_of_locals is not None and _reads_only_other_locals(
            context, file, node, names_of_locals
        ):
            continue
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
            if names_of_locals is not None and _reads_only_other_locals(
                context, file, node, names_of_locals
            ):
                continue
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
        for use in uses_of_sys_modules(context):
            is_only_a_lookup = not also_when_only_seen and not is_reachable_by_name
            if is_only_a_lookup and _only_looks_modules_up(context, use):
                continue
            yield (
                DynamicAccess.SYS_MODULES,
                f"a use of {use.description} in {use.file.path}",
                use.location,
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
        for use in _uses_of(context, _FUNCTIONS_RETURNING_A_MODULE):
            yield (
                DynamicAccess.IMPORT_MODULE,
                f"a use of {use.description} in {use.file.path}",
                use.location,
            )
        for occurrence in reads_that_make_a_module(context):
            file = context.file(occurrence.file)
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            description = f"a use of {occurrence.source_name} in {file.path}, which can make a module from a file,"
            yield DynamicAccess.IMPORT_MODULE, description, location


def _uses_of(context: AnalyzedWorkspace, suspects: SuspectPaths) -> Iterator[Use]:
    return context.bindings.meanings.uses_of(suspects)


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


def _uses_that_compute_a_member(
    context: AnalyzedWorkspace, modules: set[str]
) -> Iterator[Use]:
    """`getattr(lib, name)` on one of the modules, with a name that the code does not spell there, and `other = getattr`
    where `other` may get one of the modules.
    """
    for use in _uses_of(context, _FUNCTIONS_TAKING_THE_NAME_OF_A_MEMBER):
        spells_the_name = (
            use.call is not None
            and len(use.call.args) > 1
            and isinstance(use.call.args[1], ast.Constant)
        )
        if not spells_the_name and _gets_one_of_the_modules(context, use, modules):
            yield use


def _gets_one_of_the_modules(
    context: AnalyzedWorkspace, use: Use, modules: set[str]
) -> bool:
    if use.call is None:
        return not use.is_of_an_unknown_object and any(
            map(context.bindings.meanings.may_be_passed_on, modules)
        )
    return bool(use.call.args) and _may_be_one_of_the_modules(
        context, use.file, use.call.args[0], modules
    )


_BUILTINS_LISTING_THE_NAMES = {"frozenset", "list", "set", "sorted", "tuple"}
_METHODS_USING_ONE_MEMBER = {"__contains__", "__getitem__", "get", "pop", "setdefault"}


def _uses_no_member_named(
    context: AnalyzedWorkspace, file: SourceFile, namespace: ast.AST, names: set[str]
) -> bool:
    """Whether a namespace, such as `globals()` or `lib.__dict__`, or the list of names that `dir()` gives, is used only
    to list names, or for a member with another name that the code spells: `sorted(globals())` or `globals()["OTHER"]`.
    That a listing of names changes is a limitation (see docs/limitations.md).
    """
    if isinstance(namespace, ast.Call) and is_call_of_a_builtin(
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
            and is_call_of_a_builtin(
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


def is_call_of_a_builtin(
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


def _reads_only_other_locals(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST, names: set[str]
) -> bool:
    """`frame.f_locals["self"]`, also through a variable that holds only `frame.f_locals`, where no name is `self`.
    It may give a module, whose globals other code then reads, so this is no answer for a global.
    """
    if not (isinstance(node, ast.Attribute) and node.attr == "f_locals"):
        return False
    if any(name.startswith("__") for name in names):
        return False  # `f_locals` has a private name with that of its class
    if _reads_one_other_member(context, file, node, names):
        return True
    assignment = context.parents.of(file, node)
    if not (
        isinstance(assignment, ast.Assign)
        and len(assignment.targets) == 1
        and isinstance(assignment.targets[0], ast.Name)
    ):
        return False
    variables = context.bindings.module_of_file(file.path).occurrences_of_node(
        assignment.targets[0]
    )
    if len(variables) != 1 or not _is_of_a_function(variables[0].symbol):
        return False
    variable = variables[0].symbol
    return not any(
        _dynamic_builtin_may_use(context, name, use, [variable])
        for name, use in uses_of_dynamic_builtins(context)
    ) and all(
        occurrence is variables[0]
        or (
            occurrence.role is OccurrenceRole.READ
            and _reads_one_other_member(context, file, occurrence.node, names)
        )
        for occurrence in context.bindings.occurrences
        if variable in (occurrence.symbol, *occurrence.alternatives)
    )


def _reads_one_other_member(
    context: AnalyzedWorkspace, file: SourceFile, namespace: ast.AST, names: set[str]
) -> bool:
    """Not `frame.f_locals["price"] = 2`, which changes a variable that the refactoring may take for unchanged."""
    parent = context.parents.of(file, namespace)
    if isinstance(parent, ast.Subscript):
        reads_one = parent.value is namespace and isinstance(parent.ctx, ast.Load)
    elif isinstance(parent, ast.Attribute):
        reads_one = parent.attr == "get"
    else:
        reads_one = isinstance(parent, ast.Compare)
    return reads_one and _uses_no_member_named(context, file, namespace, names)


def _is_of_a_function(symbol: Symbol) -> bool:
    return (
        symbol.kind is SymbolKind.BINDING
        and bool(symbol.scope)
        and symbol.scope[-1].kind is ScopeKind.FUNCTION
    )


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
    return context.workspace.target.reading_it_lets_the_module_escape(
        attribute.attr, is_bound
    )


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
    calls = calls_that_may_be_of(context, _FUNCTIONS_REPLACING_AN_ATTRIBUTE)
    for file, call in calls:
        module = bindings.module_of_file(file.path)
        if not call.args:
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
                f"a use of {file.text_of(call.func)} in {file.path}, which replaces a module,",
                file.location_of_node(call),
            )


def only_leads_to_a_member(context: AnalyzedWorkspace, use: Use) -> bool:
    """`mock.patch` in `mock.patch.object`, but not in `mock.patch.__call__`."""
    parent = context.parents.of(use.file, use.node)
    return isinstance(parent, ast.Attribute) and not is_dunder_name(parent.attr)


_FUNCTIONS_REPLACING_AN_ATTRIBUTE = SuspectPaths(
    "builtins.delattr",
    "builtins.setattr",
    "unittest.mock.patch",
    "unittest.mock.patch.object",
    "*.delattr",
    "*.object",
    "*.patch",
    "*.setattr",
)


_FUNCTIONS_TAKING_NAMES_OF_ATTRIBUTES = SuspectPaths(
    *_FUNCTIONS_TAKING_THE_NAME_OF_A_MEMBER.paths,
    "operator.attrgetter",
    "operator.methodcaller",
    "*.attrgetter",
    "*.methodcaller",
    *(f"*.{name}" for name in _GETATTR_FAMILY),
)


def attribute_names_in_call(
    context: AnalyzedWorkspace, node: ast.AST | None
) -> set[str]:
    """The names in the strings that `getattr(x, "name")` or `attrgetter("a.name")` gets."""
    if not isinstance(node, ast.Call):
        return set()
    key = "calls-taking-names-of-attributes"
    if key not in context.cache:
        calls = calls_that_may_be_of(context, _FUNCTIONS_TAKING_NAMES_OF_ATTRIBUTES)
        context.cache[key] = {id(call) for _, call in calls}
    if id(node) not in context.cache[key]:
        return set()
    return {
        name
        for argument in node.args
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
        for name in argument.value.split(".")
    }


def calls_that_may_be_of(
    context: AnalyzedWorkspace, functions: SuspectPaths
) -> Iterator[tuple[SourceFile, ast.Call]]:
    """Every call of the workspace, where one of the functions is used in another way than calling it."""
    uses = list(_uses_of(context, functions))
    if not any(use.call is None and not use.is_of_an_unknown_object for use in uses):
        yield from ((use.file, use.call) for use in uses if use.call is not None)
        return
    for file in context.workspace.files.values():
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Call):
                yield file, node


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
            _use_may_give(context, use, name)
            for suspects in (
                _BUILTINS_LISTING_A_NAMESPACE,
                _FUNCTIONS_GIVING_THE_MEMBERS,
            )
            for use in _uses_of(context, suspects)
        ) or any(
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
    return False


def _use_may_give(context: AnalyzedWorkspace, use: Use, name: str) -> bool:
    call = use.call
    if call is None:
        return True
    if call.args and _cannot_be_a_module(context, use.file, call.args[0]):
        return False
    return not _uses_no_member_named(context, use.file, call, {name})


def _cannot_be_a_module(
    context: AnalyzedWorkspace, file: SourceFile, node: ast.AST
) -> bool:
    """`self` and `cls` of a method, `type(x)`, and `x.__class__`."""
    if isinstance(node, ast.Attribute):
        return node.attr == "__class__"
    if isinstance(node, ast.Call):
        return is_call_of_a_builtin(context, file, node, {"type", "super"})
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
    return positional[:1] == [bindings[0].node] and not _may_be_static(context, method)


def _may_be_static(
    context: AnalyzedWorkspace, method: ast.FunctionDef | ast.AsyncFunctionDef
) -> bool:
    """By a decorator, or because `staticmethod` is used otherwise, as in `total = staticmethod(total)`."""
    for use in _uses_of(context, _STATIC_METHODS):
        decorated = context.parents.of(use.file, use.node)
        if decorated is method or not isinstance(
            decorated, (ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            return True
    return False


def uses_of_runpy(context: AnalyzedWorkspace) -> Iterator[Use]:
    """`runpy.run_path` and `runpy.run_module` return the globals of the code that they run, which the program can go
    through and call without spelling a name.
    """
    return _uses_of(context, _FUNCTIONS_OF_RUNPY)


def uses_of_sys_modules(context: AnalyzedWorkspace) -> Iterator[Use]:
    """A module object taken from `sys.modules` can reach any global by its name."""
    return _uses_of(context, _MODULES_BY_NAME)


def _only_looks_modules_up(context: AnalyzedWorkspace, use: Use) -> bool:
    """`sys.modules[name]`, `sys.modules.get(name)`, `name in sys.modules`, or deleting an entry. Setting an entry, which
    can put another object in the place of a module, and passing the dict on do not count.
    """
    file, modules = use.file, use.node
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


def suggestion_to_allow(access: DynamicAccess) -> str:
    return (
        f"To rename anyway, which can change behavior, set the option {access.value}."
    )


def access_of_builtin(builtin_name: str, use: Use) -> DynamicAccess:
    """The kind of access that a use of eval, exec, compile, globals, locals, vars, or dir is."""
    if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
        return DynamicAccess.EVAL
    if builtin_name == "globals":
        return DynamicAccess.GLOBALS
    if builtin_name == "vars" and use.call is not None and use.call.args:
        return DynamicAccess.NAMESPACE_DICT
    return DynamicAccess.LOCALS


def uses_of_dynamic_builtins(context: AnalyzedWorkspace) -> Iterator[tuple[str, Use]]:
    """Every use of eval, exec, compile, globals, locals, vars, or dir that sees the names where it runs: `vars(x)` and
    `dir(x)` do not.
    """
    for use in _uses_of(context, _DYNAMIC_BUILTINS):
        name = use.path.rpartition(".")[2]
        call = use.call
        if call is not None and (
            (name == "compile" and _result_is_discarded(context, use.file, call))
            or (name in ("dir", "vars") and (call.args or call.keywords))
        ):
            continue
        yield name, use


def code_that_may_see_a_new_global(
    context: AnalyzedWorkspace, symbol: Symbol
) -> tuple[str, Location] | None:
    """Code that can tell that a module has the global, by its spelling, although it has no such global yet. Listings of
    names, and code that is computed in another file, are a limitation (see docs/limitations.md).
    """
    for builtin_name, use in uses_of_dynamic_builtins(context):
        is_in_the_module = use.file.module_key == symbol.module
        if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
            words = _words_of_the_literal_code(use)
            may_see = is_in_the_module if words is None else symbol.name in words
        else:
            may_see = (
                is_in_the_module
                and _dynamic_builtin_may_use(context, builtin_name, use, [symbol])
                and (
                    use.call is None
                    or not _uses_no_member_named(
                        context, use.file, use.call, {symbol.name}
                    )
                )
            )
        if may_see:
            return f"a use of {use.description} in {use.file.path}", use.location
    return None


def uses_of_callers_scope(context: AnalyzedWorkspace) -> Iterator[tuple[str, Use]]:
    """Every use of a builtin that sees the variables of the function that calls it."""
    for name, use in uses_of_dynamic_builtins(context):
        if name not in ("globals", "compile"):
            yield name, use
    for use in _uses_of(context, _SUPER):
        if use.call is None:
            yield "super", use


def calls_of_super_without_arguments(context: AnalyzedWorkspace) -> Iterator[Use]:
    """Every call that reads the first argument and the class of the function that makes it, under whatever name the
    program reaches `super`, as in `builtins.super()`.
    """
    for use in _uses_of(context, _SUPER):
        if use.call is not None and not (use.call.args or use.call.keywords):
            yield use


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


def _result_is_discarded(
    context: AnalyzedWorkspace, file: SourceFile, call: ast.Call
) -> bool:
    """`compile(...)` as a whole statement: the code object is dropped, so it can never run."""
    return isinstance(context.parents.of(file, call), ast.Expr)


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


def _scope_of(context: AnalyzedWorkspace, use: Use) -> Scope:
    names = context.bindings.module_of_file(use.file.path)
    return next(
        (
            occurrence.scope
            for node in ast.walk(use.node)
            for occurrence in names.occurrences_of_node(node)
        ),
        names.root_scope,
    )


def _dynamic_builtin_may_use(
    context: AnalyzedWorkspace,
    builtin_name: str,
    use: Use,
    symbols: list[Symbol],
    new_name: str | None = None,
) -> bool:
    file = use.file
    if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
        words = _words_of_the_literal_code(use)
        if words is not None and _WORDS_OF_CODE_THAT_FINDS_NAMES.isdisjoint(words):
            names = {symbol.name for symbol in symbols} | {new_name}
            if names.isdisjoint(words):
                return False
    if use.call is None and builtin_name != "compile":
        # `e = eval`: it sees the names of whatever code calls it, which can be anywhere
        return builtin_name != "globals" or any(s.is_module_global for s in symbols)
    call_scope = _scope_of(context, use)
    for symbol in symbols:
        if builtin_name in _SCOPE_BASED_DYNAMIC_BUILTINS:
            if symbol.is_module_global and _code_run_from(context, file).may_use(
                symbol
            ):
                return True
            if (
                symbol.module == file.module_key
                and call_scope.path[: len(symbol.scope)] == symbol.scope
            ):
                return True
        elif symbol.module != file.module_key:
            continue
        elif builtin_name == "globals":
            if symbol.is_module_global:
                return True
        elif builtin_name in _LOCALS_BUILTINS:
            if _locals_of_scope_include(context, call_scope, symbol):
                return True
    return False


_WORDS_OF_CODE_THAT_FINDS_NAMES = {
    "__builtins__", "__dict__", "__getattribute__", "__globals__", "__import__", "attrgetter", "builtins", "compile", "dir",
    "eval", "exec", "f_globals", "import", "f_locals", "getattr", "getmembers", "globals", "importlib", "inspect", "locals", "pkgutil",
    "runpy", "setattr", "delattr", "sys", "vars",
}  # fmt: skip


def _words_of_the_literal_code(use: Use) -> frozenset[str] | None:
    """The words of the code that `exec("...")` gets when it is one string literal."""
    call = use.call
    if call is None or not call.args:
        return None
    code = call.args[0]
    if not (isinstance(code, ast.Constant) and isinstance(code.value, str)):
        return None
    return words_in_text(code.value)


def code_that_is_run_may_use(context: AnalyzedWorkspace, symbol: Symbol) -> bool:
    """Whether code given to `eval` or `exec` may use, or set, the module global."""
    return any(
        name in _SCOPE_BASED_DYNAMIC_BUILTINS
        and _dynamic_builtin_may_use(context, name, use, [symbol])
        for name, use in uses_of_dynamic_builtins(context)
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
    context: AnalyzedWorkspace, scope: Scope, symbol: Symbol
) -> bool:
    """`locals()` lists the variables of the function that it runs in: its own, those of comprehensions inlined in it,
    and the free variables that it (or a function nested in it) reads from the enclosing function.
    """
    call_path = scope.path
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
    computed_reads = list(_uses_that_compute_a_member(context, modules))
    if new_name is None:
        for use in computed_reads:
            yield (
                DynamicAccess.GETATTR,
                f"{use.file.text_of(use.call or use.node)} in {use.file.path}, which computes the name of a member,",
                use.file.location_of_node(use.call or use.node),
            )
    a_listing_counts = also_when_only_seen or bool(computed_reads)
    names = {symbol.name for symbol in global_symbols}
    if new_name is not None:
        names.add(new_name)
    yield from _functions_that_find_a_member(context, modules, names, a_listing_counts)
    for file in context.workspace.files.values():
        module = context.bindings.module_of_file(file.path)
        for node in ast.walk(file.tree):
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
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == "__dir__" and _no_code_looks_for(context, names):
                        continue
                    if _imports_the_namespace_of_a_module(
                        context.workspace.target, module, alias
                    ):
                        yield (
                            DynamicAccess.NAMESPACE_DICT,
                            f"an import of {alias.name} from a module in {file.path}",
                            file.location_of_node(alias),
                        )


def _functions_that_find_a_member(
    context: AnalyzedWorkspace,
    modules: set[str],
    names: set[str],
    a_listing_counts: bool,
) -> Iterator[tuple[DynamicAccess, str, Location]]:
    """`getattr(x, "name")`, `inspect.getmembers(lib)`, and `vars(lib)`, or a use of the function that may do so."""
    for use in _uses_of(context, _FUNCTIONS_TAKING_THE_NAME_OF_A_MEMBER):
        file, call = use.file, use.call
        if call is None:
            if not _no_code_looks_for(context, names):
                description = f"a use of {use.description} in {file.path}"
                yield DynamicAccess.GETATTR, description, use.location
            continue
        module = context.bindings.module_of_file(file.path)
        for argument in call.args[1:2]:
            if (
                isinstance(argument, ast.Constant)
                and argument.value in names
                and not is_workspace_class_name(context, module, call.args[0])
            ):
                yield (
                    DynamicAccess.GETATTR,
                    f"{file.text_of(call.func)}(..., {argument.value!r}) in {file.path}",
                    file.location_of_node(call),
                )
    for use in _uses_of(context, _FUNCTIONS_GIVING_THE_MEMBERS):
        if _gets_one_of_the_modules(context, use, modules):
            yield (
                DynamicAccess.NAMESPACE_DICT,
                f"the members of a module, by {use.description} in {use.file.path}",
                use.location,
            )
    for use in _uses_of(context, _BUILTINS_LISTING_A_NAMESPACE):
        if _gets_one_of_the_modules(context, use, modules) and (
            a_listing_counts
            or use.call is None
            or not _uses_no_member_named(context, use.file, use.call, names)
        ):
            yield (
                DynamicAccess.NAMESPACE_DICT,
                f"{use.description} of a module in {use.file.path}",
                use.location,
            )


def _imports_the_namespace_of_a_module(
    target: Target, module: ModuleBindings, alias: ast.alias
) -> bool:
    """`from lib import __dict__`, `__setattr__`, and the like, as `lib.__dict__` is."""
    if not is_dunder_name(alias.name):
        return False
    return any(
        occurrence.role is OccurrenceRole.IMPORT_SOURCE_NAME
        and occurrence.symbol.kind in (SymbolKind.BINDING, SymbolKind.UNRESOLVED_NAME)
        and target.reading_it_lets_the_module_escape(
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
            if _imports_the_namespace_of_a_module(
                context.workspace.target, names, node
            ) and any(
                occurrence.symbol.module == module
                for occurrence in names.occurrences_of_node(node)
            ):
                return file.location_of_node(node)
    return None


def is_workspace_class_name(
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


def _is_a_module_that_gives_no_other(target: Target, module: str) -> bool:
    """A module of the standard library, such as `operator`, whose members lead to no global of the workspace."""
    top = module.partition(".")[0]
    return (
        target.is_of_the_standard_library(module)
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
            and not _is_a_module_that_gives_no_other(
                context.workspace.target, symbol.module
            )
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
    for file, call in calls_that_may_be_of(context, _FUNCTIONS_TAKING_PATHS):
        for argument in call.args:
            if (
                isinstance(argument, ast.Constant)
                and name in str(argument.value).split(".")[1:]
            ):
                yield (
                    f"the string {argument.value!r} in {file.path}",
                    file.location_of_node(argument),
                )
    for file, call in calls_that_may_be_of(context, _FUNCTIONS_REPLACING_KEYWORDS):
        for keyword in call.keywords:
            if keyword.arg == name:
                yield (
                    f"the keyword {name}= in {file.path}",
                    file.location_of_node(keyword),
                )


_FUNCTIONS_TAKING_PATHS = SuspectPaths("operator.attrgetter", "*.attrgetter")
_FUNCTIONS_REPLACING_KEYWORDS = SuspectPaths(
    "unittest.mock.patch.multiple", "*.multiple"
)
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
