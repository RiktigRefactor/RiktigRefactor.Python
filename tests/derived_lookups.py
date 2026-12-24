"""Derives which attributes a function or class of the standard library can look up by name on an object that it gets.

Two independent ways, whose results are joined:
- Its source is read: what flows from the parameters is followed through variables, attributes, return values, and calls,
  also of other modules, and each attribute that is read on it counts.
- It is run with an object that records what is looked up on it. That is the only way for what is written in C.
"""

from __future__ import annotations

import ast
import builtins
import collections
import collections.abc
import contextlib
import functools
import importlib
import importlib.util
import inspect
import io
import itertools
import types
from collections.abc import Callable, Iterator
from pathlib import Path

from unparsing import unparse

from riktigrefactor import newer_syntax, syntax_trees

ANY_NAME = "*"
"""Stands for what cannot be established: the object leaves what is followed, or a computed name is looked up."""

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_BUILTINS_WITH_ANOTHER_RESULT = set(
    [
        "abs",
        "ascii",
        "bin",
        "bool",
        "bytearray",
        "bytes",
        "callable",
        "chr",
        "complex",
        "float",
        "format",
        "frozenset_",
        "hash",
        "hex",
        "id",
        "input",
        "int",
        "isinstance",
        "issubclass",
        "len",
        "memoryview",
        "oct",
        "open",
        "ord",
        "pow",
        "print",
        "range",
        "repr",
        "round",
        "str",
        "sum",
        "dir",
        "any",
        "all",
        "divmod",
    ]
)
_METHODS_OF_BUILTIN_TYPES = {
    name
    for kind in (
        list,
        dict,
        set,
        frozenset,
        str,
        bytes,
        bytearray,
        tuple,
        types.GeneratorType,
        types.MethodType,
    )
    for name in dir(kind)
    if not name.startswith("__")
} | {"appendleft", "extendleft", "popleft", "rotate"}


_COMPUTED_NAMES_THAT_ARE_KNOWN = {
    "copy._reconstruct": "The names are those that the object itself gives as its state.",
    "dataclasses._asdict_inner": "The names are the fields of the class of the object, which is then a dataclass.",
    "dataclasses._astuple_inner": "As _asdict_inner.",
    "dataclasses._replace": "As _asdict_inner.",
    "dataclasses.replace": "As _asdict_inner; before Python 3.13 it does the work of _replace.",
    "functools.update_wrapper": "The names are WRAPPER_ASSIGNMENTS and WRAPPER_UPDATES, which are all special.",
}

_FUNCTIONS_RUNNING_ONLY_TO_DECORATE_A_CLASS = {
    "dataclasses._hash_set_none",
    "dataclasses._hash_add",
    "dataclasses._hash_exception",
}
"""They are stored in a table, but no function that gets an object calls them."""


def is_special(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


class _Module:
    def __init__(self, name: str, tree: ast.Module) -> None:
        self.name = name
        self.tree = tree
        self.functions: dict[str, list[ast.AST]] = {}
        self.classes: dict[str, list[ast.ClassDef]] = {}
        self.imports: dict[str, tuple[str, str | None]] = {}
        self.assigned: dict[str, list[ast.expr]] = {}
        self.owner: dict[ast.AST, ast.AST | None] = {}
        self.class_of: dict[ast.AST, ast.ClassDef] = {}
        self.bound: dict[ast.AST, set[str]] = {}
        self.globals_of: dict[ast.AST, set[str]] = {}
        self._read(tree, None, None)

    def _read(
        self, node: ast.AST, owner: ast.AST | None, holder: ast.ClassDef | None
    ) -> None:
        for child in ast.iter_child_nodes(node):
            inner_owner, inner_holder = owner, holder
            if isinstance(child, _FUNCTIONS):
                self.owner[child] = owner
                if not isinstance(child, ast.Lambda):
                    self.functions.setdefault(child.name, []).append(child)
                    if holder is not None and owner is None:
                        self.class_of[child] = holder
                inner_owner, inner_holder = child, None
                a = child.args
                self.bound[child] = {
                    p.arg
                    for p in [
                        *a.posonlyargs,
                        *a.args,
                        *a.kwonlyargs,
                        *filter(None, (a.vararg, a.kwarg)),
                    ]
                }
            elif isinstance(child, ast.ClassDef):
                self.classes.setdefault(child.name, []).append(child)
                inner_holder = child
            elif isinstance(child, (ast.Import, ast.ImportFrom)):
                self._read_import(child)
            elif isinstance(child, (ast.Global, ast.Nonlocal)) and owner is not None:
                self.globals_of.setdefault(owner, set()).update(child.names)
            elif isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        self.assigned.setdefault(target.id, []).append(child.value)
                    elif isinstance(target, ast.Attribute):
                        self.assigned.setdefault(target.attr, []).append(child.value)
            elif (
                isinstance(child, ast.Name)
                and isinstance(child.ctx, ast.Store)
                and owner is not None
            ):
                self.bound[owner].add(child.id)
            self._read(child, inner_owner, inner_holder)

    @functools.lru_cache(maxsize=None)
    def used_as_values(self) -> list[ast.expr]:
        """Functions that the module stores, such as `dispatch[int] = _copy_immutable`, or puts in a display."""
        stored: list[ast.expr] = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Subscript) for t in node.targets
            ):
                stored.append(node.value)
            elif isinstance(node, ast.Dict):
                stored += node.values
            elif isinstance(node, (ast.List, ast.Tuple)) and isinstance(
                node.ctx, ast.Load
            ):
                stored += node.elts
        return [
            n
            for n in stored
            if isinstance(n, ast.Name)
            and n.id in self.functions
            and n.id not in self.imports
            and f"{self.name}.{n.id}" not in _FUNCTIONS_RUNNING_ONLY_TO_DECORATE_A_CLASS
        ]

    def _read_import(self, node: ast.Import | ast.ImportFrom) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                self.imports[alias.asname or alias.name.partition(".")[0]] = (
                    alias.name if alias.asname else alias.name.partition(".")[0],
                    None,
                )
            return
        base = node.module or ""
        if node.level:
            package = (
                self.name if _is_package(self.name) else self.name.rpartition(".")[0]
            )
            for _ in range(node.level - 1):
                package = package.rpartition(".")[0]
            base = f"{package}.{base}" if base else package
        for alias in node.names:
            if alias.name == "*":
                self.imports.setdefault("*", (base, None))
                self.imports["* " + base] = (base, None)
            else:
                self.imports[alias.asname or alias.name] = (base, alias.name)


@functools.lru_cache(maxsize=None)
def _is_package(name: str) -> bool:
    spec = importlib.util.find_spec(name)
    return spec is not None and spec.submodule_search_locations is not None


@functools.lru_cache(maxsize=None)
def module_named(name: str) -> _Module | None:
    """The module read from its source; None when it is written in C or does not exist here."""
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return None
    if spec is None:
        return None
    if not spec.origin or not spec.origin.endswith(".py"):
        # a frozen module, such as os; the spec of os.path has the name posixpath or ntpath
        path = Path(ast.__file__).parent / spec.name.replace(".", "/")
        sources = [path.with_name(f"{path.name}.py"), path / "__init__.py"]
        source = next((s for s in sources if s.exists()), None)
        if source is None:
            return None
    else:
        source = Path(spec.origin)
    tree = syntax_trees.parse(source.read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _tell_apart_rebound_parameters(node)
    return _Module(name, tree)


def _tell_apart_rebound_parameters(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> None:
    """Gives a parameter another name from where `s = to_bytes(s)` rebinds it, in a statement that always runs.

    What is looked up on `s` after that is not looked up on the object that the function gets, unless the value holds it.
    """
    if any(
        isinstance(
            node, (*_FUNCTIONS, *_COMPREHENSIONS, ast.ClassDef, newer_syntax.Match)
        )
        for statement in function.body
        for node in ast.walk(statement)
    ):
        return
    a = function.args
    parameters = {p.arg for p in [*a.posonlyargs, *a.args, *a.kwonlyargs]}
    for index, statement in enumerate(function.body):
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
            continue
        target = statement.targets[0]
        if not isinstance(target, ast.Name) or target.id not in parameters:
            continue
        parameters.remove(target.id)
        old_name, new_name = target.id, f"{target.id} rebound"
        target.id = new_name
        for later in function.body[index + 1 :]:
            for node in ast.walk(later):
                if isinstance(node, ast.Name) and node.id == old_name:
                    node.id = new_name


def _is_replaced_by_a_class_in_c(module: _Module, name: str) -> bool:
    """Whether the class statement is a fallback that does not run, such as the one of functools.partial.

    A class that a class statement makes has functions, or `__firstlineno__` from Python 3.13.
    """
    if name not in module.imports or name not in module.classes:
        return False
    kind = getattr(importlib.import_module(module.name), name, None)
    return (
        isinstance(kind, type)
        and "__firstlineno__" not in vars(kind)
        and not any(isinstance(v, types.FunctionType) for v in vars(kind).values())
    )


class Flow:
    """What can be looked up on an object that flows into some parameters, by the source."""

    def __init__(self, module: _Module) -> None:
        self.home = module
        self.modules = {module.name: module}
        self.names: set[str] = set()
        self.why: list[str] = []
        self.variables: set[tuple[ast.AST | str, str]] = set()
        self.fields: set[tuple[str, str]] = set()
        self.returns: set[ast.AST] = set()
        self.running: dict[ast.AST, _Module] = {}
        self.changed = True
        self.members: dict[tuple[str, str, int], tuple[list, list[str]]] = {}

    def add(self, where: set, what: object) -> None:
        if what not in where:
            where.add(what)
            self.changed = True

    def run(self) -> set[str]:
        while self.changed:
            self.changed = False
            for function, module in list(self.running.items()):
                _Body(self, module, function).follow()
        return self.names

    def look_up(self, name: str, why: str) -> None:
        if name not in self.names and not is_special(name):
            if name == ANY_NAME and any(
                why.startswith(place) for place in _COMPUTED_NAMES_THAT_ARE_KNOWN
            ):
                return
            if name == ANY_NAME:
                self.why.append(str(why))
            self.add(self.names, name)

    def start(self, module: _Module, function: ast.AST) -> None:
        if function not in self.running:
            self.running[function] = module
            self.changed = True

    def give(
        self, module: _Module, function: ast.AST, parameters: list[ast.arg]
    ) -> None:
        self.start(module, function)
        for parameter in parameters:
            self.add(self.variables, (function, parameter.arg))

    def construct(
        self, module: _Module, node: ast.ClassDef
    ) -> list[tuple[_Module, ast.AST]]:
        """The constructors of a class, whose other methods can all run later."""
        constructors = []
        pending, seen = [(module, node)], set()
        while pending:
            holder_module, holder = pending.pop()
            if holder in seen:
                continue
            seen.add(holder)
            for statement in holder.body:
                if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.start(holder_module, statement)
                    if statement.name in ("__init__", "__new__", "__post_init__"):
                        constructors.append((holder_module, statement))
            for base in holder.bases:
                found, _ = self.find(holder_module, base, holder)
                pending += [(m, n) for m, n in found if isinstance(n, ast.ClassDef)]
        return constructors

    def load(self, name: str) -> _Module | None:
        module = module_named(name)
        if module is not None:
            self.modules[name] = module
        return module

    def member(
        self, module_name: str, name: str, depth: int = 0
    ) -> tuple[list[tuple[_Module, ast.AST]], list[str]]:
        """What a name of a module is: functions and classes with source, and paths of those in C.

        A function of `re` counts as one in C: it handles its patterns by the same names as the object that it gets.
        """
        if module_name == "re":
            return [], [f"re.{name}"]
        key = (module_name, name, depth)
        if key not in self.members:
            self.members[key] = self.read_member(module_name, name, depth)
        found, in_c = self.members[key]
        return [*found], [*in_c]

    def read_member(
        self, module_name: str, name: str, depth: int
    ) -> tuple[list[tuple[_Module, ast.AST]], list[str]]:
        module = self.load(module_name)
        if module is None:
            return [], [f"{module_name}.{name}"]
        found: list[tuple[_Module, ast.AST]] = []
        in_c: list[str] = []
        classes = module.classes.get(name, [])
        if _is_replaced_by_a_class_in_c(module, name):
            classes = []
        for node in [*module.functions.get(name, []), *classes]:
            if module.owner.get(node) is None and node not in module.class_of:
                found.append((module, node))
        if depth > 6:
            return found, in_c
        if name in module.imports:
            base, member = module.imports[name]
            if member is not None:
                more = self.member(base, member, depth + 1)
                found, in_c = found + more[0], in_c + more[1]
        elif not found:
            for value in module.assigned.get(name, []):
                more = self.find(module, value, None, depth + 1)
                found, in_c = found + more[0], in_c + more[1]
            for key, (base, _) in module.imports.items():
                if key.startswith("* ") and _has(base, name):
                    more = self.member(base, name, depth + 1)
                    found, in_c = found + more[0], in_c + more[1]
        return found, in_c

    def find(
        self, module: _Module, node: ast.expr, function: ast.AST | None, depth: int = 0
    ) -> tuple[list[tuple[_Module, ast.AST]], list[str]]:
        """What the expression can be, of the functions and classes with source, and paths of those in C."""
        if isinstance(node, ast.Lambda):
            return [(module, node)], []
        if isinstance(node, (ast.IfExp, ast.BoolOp)):
            parts = (
                [node.body, node.orelse] if isinstance(node, ast.IfExp) else node.values
            )
            results = [self.find(module, part, function, depth) for part in parts]
            return [x for r in results for x in r[0]], [
                x for r in results for x in r[1]
            ]
        if isinstance(node, ast.Name):
            scope = function
            while isinstance(scope, _FUNCTIONS):
                inside = [
                    (module, f)
                    for f in module.functions.get(node.id, [])
                    if module.owner.get(f) is scope
                ]
                if inside:
                    return inside, []
                scope = module.owner.get(scope)
            if hasattr(builtins, node.id) and not any(
                node.id in names
                for names in (
                    module.functions,
                    module.classes,
                    module.imports,
                    module.assigned,
                )
            ):
                return [], [f"builtins.{node.id}"]
            return self.member(module.name, node.id, depth)
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in module.imports
        ):
            base, member = module.imports[node.value.id]
            path = f"{base}.{member}" if member else base
            if _exists(path):
                return self.member(path, node.attr, depth)
        if isinstance(node, ast.Call):
            is_getattr = isinstance(node.func, ast.Name) and node.func.id == "getattr"
            name = node.args[1] if is_getattr and len(node.args) > 1 else None
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                # What it gives is the attribute, and not getattr itself.
                attribute = ast.Attribute(node.args[0], name.value, ast.Load())
                return self.find(module, attribute, function, depth)
            return self.find(module, node.func, function, depth)
        return [], []

    def named(self, module: _Module, name: str) -> list[tuple[_Module, ast.AST]]:
        """Every method of that name in the same package, or in a module that has been reached."""
        package = module.name.partition(".")[0]
        return [
            (other, function)
            for other in list(self.modules.values())
            if other.name.partition(".")[0] == package or other is self.home
            for function in other.functions.get(name, [])
        ]


@functools.lru_cache(maxsize=None)
def _exists(path: str) -> bool:
    try:
        return importlib.util.find_spec(path) is not None
    except (AttributeError, ImportError, ValueError):  # AttributeError before 3.7
        return False


@functools.lru_cache(maxsize=None)
def _has(module_name: str, name: str) -> bool:
    try:
        return hasattr(importlib.import_module(module_name), name)
    except ImportError:
        return False


class _Place:
    def __init__(self, body: _Body, node: ast.AST) -> None:
        self.body, self.node = body, node

    def __str__(self) -> str:
        return self.body.text_of(self.node)

    def startswith(self, text: str) -> bool:
        return str(self).startswith(text)


class _Body:
    def __init__(self, flow: Flow, module: _Module, function: ast.AST) -> None:
        self.flow = flow
        self.module = module
        self.function = function

    def follow(self) -> None:
        if isinstance(self.function, ast.Lambda):
            if self.value(self.function.body):
                self.flow.add(self.flow.returns, self.function)
            return
        for statement in self.function.body:
            self.statement(statement)

    def at(self, node: ast.AST) -> _Place:
        return _Place(self, node)

    def text_of(self, node: ast.AST) -> str:
        return f"{self.module.name}.{getattr(self.function, 'name', '<lambda>')}:{getattr(node, 'lineno', 0)} {unparse(node)[:80]}"

    # ---- statements ----

    def statement(self, node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self.flow.start(self.module, node)
            for default in [*node.args.defaults, *filter(None, node.args.kw_defaults)]:
                if self.value(default):
                    a = node.args
                    for parameter in [*a.posonlyargs, *a.args, *a.kwonlyargs]:
                        self.flow.add(self.flow.variables, (node, parameter.arg))
            return
        if isinstance(node, ast.ClassDef):
            for statement in node.body:
                self.statement(statement)
            return
        if isinstance(node, (ast.If, ast.While)):
            excluded = self.only_for_another_type(node.test)
            self.value(node.test)
            if not excluded:
                for statement in node.body:
                    self.statement(statement)
            for statement in node.orelse:
                self.statement(statement)
            return
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            if node.value is not None and self.value(node.value):
                for target in (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                ):
                    self.store(target)
            elif isinstance(node, ast.AugAssign) and self.value(node.target):
                pass
            for target in (
                node.targets if isinstance(node, ast.Assign) else [node.target]
            ):
                for inner in ast.walk(target):
                    if isinstance(inner, ast.Attribute) and self.value(inner.value):
                        self.flow.look_up(inner.attr, self.at(node))
            return
        if isinstance(node, (ast.For, ast.AsyncFor)):
            if self.value(node.iter):
                self.store(node.target)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if self.value(item.context_expr) and item.optional_vars is not None:
                    self.store(item.optional_vars)
        elif isinstance(node, ast.Return):
            if node.value is not None and self.value(node.value):
                self.flow.add(self.flow.returns, self.function)
            return
        elif isinstance(node, ast.Raise):
            if node.exc is not None:
                self.value(
                    node.exc
                )  # what an exception holds is printed, or reaches the workspace again
            return
        elif isinstance(node, newer_syntax.Match):
            if self.value(node.subject):
                for case in node.cases:
                    for pattern in ast.walk(case.pattern):
                        if isinstance(pattern, newer_syntax.MatchClass):
                            for name in pattern.kwd_attrs:
                                self.flow.look_up(name, self.at(node))
                        name = getattr(pattern, "name", None) or getattr(
                            pattern, "rest", None
                        )
                        if isinstance(name, str):
                            self.flow.add(self.flow.variables, (self.function, name))
        for child in ast.iter_child_nodes(node):
            if isinstance(
                child, (ast.stmt, ast.ExceptHandler, newer_syntax.match_case)
            ):
                self.statement(child)
            elif isinstance(child, ast.expr) and not isinstance(
                node, (ast.For, ast.AsyncFor)
            ):
                self.value(child)

    def only_for_another_type(self, test: ast.expr) -> bool:
        """`isinstance(x, dict)` is false for an object of a class of the workspace that has no base class."""
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            return any(self.only_for_another_type(value) for value in test.values)
        if isinstance(test, ast.BoolOp):
            return all(self.only_for_another_type(value) for value in test.values)
        if (
            not isinstance(test, ast.Call)
            or not isinstance(test.func, ast.Name)
            or len(test.args) != 2
        ):
            return False
        if test.func.id not in (
            "isinstance",
            "_isinstance",
            "issubclass",
        ) or not isinstance(test.args[0], ast.Name):
            return False
        return self.value(test.args[0]) and self.is_type_without_a_hook(test.args[1])

    def is_type_without_a_hook(self, node: ast.expr) -> bool:
        if isinstance(node, ast.Tuple):
            return all(self.is_type_without_a_hook(element) for element in node.elts)
        try:
            kind = eval(unparse(node), vars(importlib.import_module(self.module.name)))
        except Exception:
            return False
        kinds = kind if isinstance(kind, tuple) else (kind,)
        return all(
            (isinstance(k, type) and not hasattr(type(k), "__instancecheck__"))
            or (
                isinstance(k, type)
                and "__subclasshook__" not in vars(k)
                and not isinstance(object(), k)
            )
            for k in kinds
        )

    def store(self, target: ast.expr) -> None:
        flow = self.flow
        if isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                self.store(element)
        elif isinstance(target, ast.Starred):
            self.store(target.value)
        elif isinstance(target, ast.Name):
            flow.add(flow.variables, (self.scope_of(target.id), target.id))
        elif isinstance(target, ast.Attribute):
            if (
                isinstance(target.value, ast.Name)
                and target.value.id in self.module.imports
            ):
                base, member = self.module.imports[target.value.id]
                if member is None:
                    flow.look_up(ANY_NAME, self.at(target))
            flow.add(flow.fields, (self.module.name.partition(".")[0], target.attr))
        elif isinstance(target, (ast.Subscript, ast.Call)):
            self.store_in_root(target)

    def store_in_root(self, node: ast.expr) -> None:
        while isinstance(node, (ast.Subscript, ast.Call)):
            node = node.value if isinstance(node, ast.Subscript) else node.func
            if (
                isinstance(node, ast.Attribute)
                and node.attr in _METHODS_OF_BUILTIN_TYPES
            ):
                node = node.value
        if isinstance(node, (ast.Name, ast.Attribute)):
            self.store(node)

    def scope_of(self, name: str) -> ast.AST | str:
        scope = self.function
        while scope is not None:
            if name in self.module.globals_of.get(scope, ()):
                scope = self.module.owner.get(scope)
                continue
            if name in self.module.bound.get(scope, ()):
                return scope
            scope = self.module.owner.get(scope)
        return self.module.name

    # ---- expressions: whether the value can be, or hold, the object ----

    def value(self, node: ast.AST) -> bool:
        flow = self.flow
        if isinstance(node, (ast.Constant, ast.JoinedStr)):
            for child in ast.iter_child_nodes(node):
                self.value(child)
            return False
        if isinstance(node, ast.FormattedValue):
            self.value(node.value)
            return False
        if isinstance(node, ast.Name):
            scope = self.scope_of(node.id)
            if scope == self.module.name and (
                node.id in self.module.functions or node.id in self.module.classes
            ):
                for module, found in flow.find(self.module, node, self.function)[0]:
                    if not isinstance(found, ast.ClassDef):
                        flow.start(module, found)
            return (scope, node.id) in flow.variables
        if isinstance(node, ast.Attribute):
            if self.value(node.value):
                flow.look_up(node.attr, self.at(node))
                return not is_special(node.attr) or node.attr in (
                    "__class__",
                    "__dict__",
                    "__iter__",
                    "__next__",
                    "__self__",
                )
            return (self.module.name.partition(".")[0], node.attr) in flow.fields
        if isinstance(node, ast.Lambda):
            flow.start(self.module, node)
            return False
        if isinstance(node, _COMPREHENSIONS):
            for generator in node.generators:
                if self.value(generator.iter):
                    self.store(generator.target)
                for condition in generator.ifs:
                    self.value(condition)
            if isinstance(node, ast.DictComp):
                return any(
                    [self.value(n) for n in (node.key, node.value) if n is not None]
                )
            return self.value(node.elt)
        if isinstance(node, ast.Call):
            return self.call(node)
        if isinstance(node, ast.Compare):
            for child in ast.iter_child_nodes(node):
                self.value(child)
            return False
        if isinstance(node, ast.UnaryOp):
            self.value(node.operand)
            return False
        if isinstance(node, ast.IfExp):
            self.value(node.test)
            results = [self.value(node.orelse)]
            if not self.only_for_another_type(node.test):
                results.append(self.value(node.body))
            return any(results)
        if isinstance(node, ast.BoolOp):
            results = []
            for value in node.values:
                results.append(self.value(value))
                if isinstance(node.op, ast.And) and self.only_for_another_type(value):
                    break
            return any(results)
        if isinstance(node, ast.BinOp):
            results = [self.value(node.left), self.value(node.right)]
            return any(results) and isinstance(
                node.op, (ast.Add, ast.BitOr, ast.Mult, ast.BitAnd, ast.Sub)
            )
        if isinstance(node, newer_syntax.NamedExpr):
            result = self.value(node.value)
            if result:
                self.store(node.target)
            return result
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if key is None and self.value(value):
                    flow.look_up("keys", self.at(node))
            return any(
                [self.value(n) for n in [*node.keys, *node.values] if n is not None]
            )
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            result = node.value is not None and self.value(node.value)
            if result:
                flow.add(flow.returns, self.function)
                if isinstance(node, ast.YieldFrom):
                    for name in ("send", "throw", "close"):
                        flow.look_up(name, self.at(node))
            return result
        return any(
            [
                self.value(child)
                for child in ast.iter_child_nodes(node)
                if isinstance(child, ast.expr)
            ]
        )

    def call(self, call: ast.Call) -> bool:
        flow, function = self.flow, call.func
        arguments = [*call.args, *(k.value for k in call.keywords)]
        given = [a for a in arguments if self.value(a)]
        for keyword in call.keywords:
            if keyword.arg is None and keyword.value in given:
                flow.look_up("keys", self.at(call))
        functions_given = [
            f
            for a in arguments
            if isinstance(a, (ast.Name, ast.Attribute, ast.Lambda))
            for f in self.functions(a)
        ]
        if given:
            for module, found in functions_given:
                if not isinstance(found, ast.ClassDef):
                    a = found.args
                    flow.give(
                        module,
                        found,
                        [
                            *a.posonlyargs,
                            *a.args,
                            *a.kwonlyargs,
                            *filter(None, (a.vararg, a.kwarg)),
                        ],
                    )
        if isinstance(function, ast.Name):
            if self.value(function):
                return True  # it calls the object, which is a special method
            found, in_c = flow.find(self.module, function, self.function)
            if not found and not in_c:
                if given:
                    self.call_of_unknown(call, function.id)
                return bool(given)
            return self.call_of(call, found, in_c, given)
        if isinstance(function, ast.Attribute):
            found, in_c = flow.find(self.module, function, self.function)
            if found or in_c:
                return self.call_of(call, found, in_c, given)
            if self.value(function.value):
                flow.look_up(function.attr, self.at(call))
                return True
            name = function.attr
            methods = flow.named(self.module, name)
            result = (self.module.name.partition(".")[0], name) in flow.fields
            if methods:
                result |= self.call_of(call, methods, [], given)
            if given and name in _METHODS_OF_BUILTIN_TYPES:
                for looked_up in looked_up_by_methods_of(
                    BUILTIN_TYPES + _TYPES_LIKE_BUILTIN_ONES
                ).get(name, ()):
                    flow.look_up(looked_up, self.at(call))
                if name not in (
                    "join",
                    "format",
                    "startswith",
                    "endswith",
                    "encode",
                    "decode",
                    "index",
                    "count",
                ):
                    self.store_in_root(function.value)
            elif given and not methods:
                self.call_of_unknown(call, name)
            return result or bool(given)
        self.value(function)
        if given:
            self.call_of_unknown(call, unparse(function))
        return bool(given)

    def functions(self, node: ast.expr) -> list[tuple[_Module, ast.AST]]:
        found, _ = self.flow.find(self.module, node, self.function)
        if not found and isinstance(node, ast.Attribute):
            found = self.flow.named(self.module, node.attr)
        return found

    def call_of_unknown(self, call: ast.Call, name: str) -> None:
        """A callable in a variable: a function of the caller, or one that the module itself uses as a value."""
        given = [
            a for a in [*call.args, *(k.value for k in call.keywords)] if self.value(a)
        ]
        callee = call.func
        is_own_class = (
            (isinstance(callee, ast.Attribute) and callee.attr == "__class__")
            or (isinstance(callee, ast.Name) and callee.id == "cls")
            or (
                isinstance(callee, ast.Call)
                and getattr(callee.func, "id", "") == "type"
            )
        )
        if is_own_class:
            function = self.function
            while function is not None and function not in self.module.class_of:
                function = self.module.owner.get(function)
            if function is not None:
                self.call_of(
                    call, [(self.module, self.module.class_of[function])], [], given
                )
                return
        found, in_c = [], []
        for value in [
            *self.module.assigned.get(name, []),
            *self.module.used_as_values(),
        ]:
            more = self.flow.find(self.module, value, self.function)
            if (
                not any(more)
                and isinstance(value, ast.Attribute)
                and value.attr in _METHODS_OF_BUILTIN_TYPES
            ):
                for looked_up in looked_up_by_methods_of(
                    BUILTIN_TYPES + _TYPES_LIKE_BUILTIN_ONES
                ).get(value.attr, ()):
                    self.flow.look_up(looked_up, self.at(call))
                self.store_in_root(value.value)
            found, in_c = (
                found + more[0],
                in_c + [path for path in more[1] if path != "builtins.print"],
            )
        self.call_of(call, list(dict.fromkeys(found)), list(dict.fromkeys(in_c)), given)

    def call_of(
        self,
        call: ast.Call,
        found: list[tuple[_Module, ast.AST]],
        in_c: list[str],
        given: list[ast.expr],
    ) -> bool:
        flow = self.flow
        result = False
        for module, node in found:
            functions = (
                flow.construct(module, node)
                if isinstance(node, ast.ClassDef)
                else [(module, node)]
            )
            is_class = isinstance(node, ast.ClassDef)
            if is_class and given and not functions:
                for path in self.bases_in_c(module, node):
                    in_c = [*in_c, path]
            for function_module, function in functions:
                flow.start(function_module, function)
                flow.give(
                    function_module,
                    function,
                    self.parameters(function_module, function, call, given),
                )
                result |= function in flow.returns
            result |= is_class and bool(given)
        for path in in_c:
            result |= self.call_in_c(call, path, given)
        return result

    def bases_in_c(self, module: _Module, node: ast.ClassDef) -> list[str]:
        return [
            path
            for base in node.bases
            for path in self.flow.find(module, base, None)[1]
        ]

    def call_in_c(self, call: ast.Call, path: str, given: list[ast.expr]) -> bool:
        flow = self.flow
        if not given:
            return False
        name = path.rpartition("builtins.")[2]
        if path.startswith("builtins."):
            if (
                name in ("getattr", "hasattr", "setattr", "delattr")
                and len(call.args) > 1
            ):
                if call.args[0] in given:
                    flow.look_up(self.text_of_constant(call.args[1]), self.at(call))
                if name == "setattr" and call.args[-1] in given:
                    name_set = self.text_of_constant(call.args[1])
                    if name_set != ANY_NAME:
                        flow.add(
                            flow.fields, (self.module.name.partition(".")[0], name_set)
                        )
                    else:
                        flow.look_up(ANY_NAME, self.at(call))
                return name == "getattr"
            if name in ("exec", "eval", "compile", "vars", "__import__"):
                flow.look_up(ANY_NAME, self.at(call))
            if name in (
                "isinstance",
                "issubclass",
                "type",
                "super",
                "property",
                "staticmethod",
                "classmethod",
            ):
                return name not in ("isinstance", "issubclass")
        for looked_up in looked_up_when_run(path):
            if (
                looked_up in ("write", "flush")
                and name == "print"
                and not any(k.value in given for k in call.keywords if k.arg == "file")
            ):
                continue
            flow.look_up(looked_up, self.at(call))
        return name not in _BUILTINS_WITH_ANOTHER_RESULT

    def text_of_constant(self, node: ast.expr) -> str:
        """The string that the expression is, also as a constant of the module, or ANY_NAME."""
        if (
            isinstance(node, ast.Name)
            and len(self.module.assigned.get(node.id, [])) == 1
        ):
            node = self.module.assigned[node.id][0]
        return node.value if isinstance(node, ast.Constant) else ANY_NAME

    def parameters(
        self, module: _Module, function: ast.AST, call: ast.Call, given: list[ast.expr]
    ) -> list[ast.arg]:
        a = function.args
        positional = [*a.posonlyargs, *a.args]
        every = [*positional, *a.kwonlyargs, *filter(None, (a.vararg, a.kwarg))]
        is_static = any(
            getattr(d, "id", "") == "staticmethod"
            for d in getattr(function, "decorator_list", ())
        )
        if function in module.class_of and not is_static:
            positional = positional[1:]
        found = []
        for argument in given:
            if argument in call.args:
                index = call.args.index(argument)
                if any(isinstance(x, ast.Starred) for x in call.args[: index + 1]):
                    found += [p for p in every if p not in positional[:0]]
                elif index < len(positional):
                    found.append(positional[index])
                elif a.vararg:
                    found.append(a.vararg)
            else:
                name = next(k.arg for k in call.keywords if k.value is argument)
                if name is None:
                    found += every
                else:
                    found += [p for p in every if p.arg == name] or (
                        [a.kwarg] if a.kwarg else []
                    )
        return found


# ---- running with an object that records ----


class Recorder:
    def __init__(
        self, names: set[str], depth: int = 0, denied: frozenset[str] = frozenset()
    ) -> None:
        object.__setattr__(self, "_denied", denied)
        object.__setattr__(self, "_names", names)
        object.__setattr__(self, "_depth", depth)
        object.__setattr__(self, "_left", 2)

    def __getattribute__(self, name: str) -> object:
        names = object.__getattribute__(self, "_names")
        if is_special(name):
            return object.__getattribute__(self, name)
        names.add(name)
        if object.__getattribute__(
            self, "_depth"
        ) > 3 or name in object.__getattribute__(self, "_denied"):
            raise AttributeError(name)
        return Recorder(
            names,
            object.__getattribute__(self, "_depth") + 1,
            object.__getattribute__(self, "_denied"),
        )

    def __setattr__(self, name: str, value: object) -> None:
        object.__getattribute__(self, "_names").add(name)

    def __call__(self, *arguments: object, **keywords: object) -> object:
        depth = object.__getattribute__(self, "_depth")
        return Recorder(
            object.__getattribute__(self, "_names"),
            depth + 1,
            object.__getattribute__(self, "_denied"),
        )

    def __iter__(self) -> Recorder:
        return self

    def __next__(self) -> object:
        left = object.__getattribute__(self, "_left")
        if left == 0:
            raise StopIteration
        object.__setattr__(self, "_left", left - 1)
        return Recorder(
            object.__getattribute__(self, "_names"),
            object.__getattribute__(self, "_depth") + 1,
            object.__getattribute__(self, "_denied"),
        )

    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: object) -> object:
        if isinstance(index, int) and index > 2:
            raise IndexError
        return Recorder(
            object.__getattribute__(self, "_names"),
            object.__getattribute__(self, "_depth") + 1,
            object.__getattribute__(self, "_denied"),
        )

    def __setitem__(self, index: object, value: object) -> None: ...

    def __hash__(self) -> int:
        return 1

    def __eq__(self, other: object) -> bool:
        return False

    def __lt__(self, other: object) -> bool:
        return True

    def __enter__(self) -> Recorder:
        return self

    def __exit__(self, *_: object) -> None: ...

    def __fspath__(self) -> str:
        return "no-such-directory/no-such-file"


_A_STRING = "a_string"
"""A name that a function gets from its caller is written in the program, where it is looked for."""


class RecorderOfMapping(Recorder):
    """A library may ask with isinstance, and then use the names that the type promises."""


class RecorderOfSequence(Recorder):
    """As RecorderOfMapping."""


collections.abc.MutableMapping.register(RecorderOfMapping)
collections.abc.MutableSequence.register(RecorderOfSequence)


def _argument_lists(
    names: set[str], denied: frozenset[str], kind: type[Recorder]
) -> list[list[object]]:
    def new() -> Recorder:
        return kind(names, 0, denied)

    def pool() -> list[object]:
        return [
            new(),
            [new()],
            {"a": new()},
            1,
            _A_STRING,
            abs,
            b"ab",
            None,
            iter([new(), new()]),
        ]

    size = len(pool())
    lists = []
    for count in (1, 2, 3):
        for indexes in itertools.product(range(size), repeat=count):
            if any(i in (0, 1, 2, 8) for i in indexes) and (
                count < 3 or set(indexes) <= {0, 3, 4, 5}
            ):
                fresh = [pool() for _ in indexes]
                lists.append([fresh[p][i] for p, i in enumerate(indexes)])
    return lists


@contextlib.contextmanager
def _no_output() -> Iterator[None]:
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        yield


def record(function: Callable) -> set[str]:
    """What the function looks up on the objects, also when they do not have what it has looked up before."""
    names = _record(function, frozenset())
    if names:
        for denied in [names, *({name} for name in sorted(names))]:
            names = names | _record(function, frozenset(denied))
    return names


def _record(function: Callable, denied: frozenset[str]) -> set[str]:
    names: set[str] = set()
    kinds = [Recorder] if denied else [Recorder, RecorderOfMapping, RecorderOfSequence]
    for arguments in [
        arguments
        for kind in kinds
        for arguments in _argument_lists(names, denied, kind)
    ]:
        try:
            with _no_output():
                result = function(*arguments)
            if hasattr(result, "__next__") and not isinstance(result, Recorder):
                for _ in range(3):
                    next(result)
        except Exception:
            pass
    try:
        parameters = [
            p.name
            for p in inspect.signature(function).parameters.values()
            if p.kind is p.KEYWORD_ONLY
        ]
    except (ValueError, TypeError):
        parameters = []
    for parameter in parameters:
        for arguments in ([], [Recorder(names, 0, denied)], [[1, 2]], ["a"]):
            try:
                with _no_output():
                    function(*arguments, **{parameter: Recorder(names, 0, denied)})
            except Exception:
                pass
    return {
        name
        for name in names
        if not is_special(name) and name != _A_STRING and name not in _A_STRING
    }


_NEVER_RUN = {
    "builtins.input", "builtins.breakpoint", "builtins.help", "builtins.exit", "builtins.quit", "builtins.copyright",
    "builtins.credits", "builtins.license",
}  # fmt: skip


@functools.lru_cache(maxsize=None)
def looked_up_when_run(path: str) -> frozenset[str]:
    if path in _NEVER_RUN:
        return frozenset({ANY_NAME})
    module_name, _, name = path.rpartition(".")
    try:
        function = getattr(importlib.import_module(module_name), name)
    except (ImportError, AttributeError):
        return frozenset()
    return frozenset(record(function)) if callable(function) else frozenset()


def _method_of_new_object(make: object, name: str) -> object:
    return lambda *arguments, **keywords: getattr(make(), name)(*arguments, **keywords)


BUILTIN_TYPES = (
    lambda: [1], lambda: {"a": 1}, lambda: {1}, lambda: "a", lambda: b"a", lambda: bytearray(b"a"), lambda: (1,),
    lambda: frozenset({1}),
)  # fmt: skip
_TYPES_LIKE_BUILTIN_ONES = (
    lambda: collections.deque([1]), lambda: collections.OrderedDict(a=1), lambda: collections.defaultdict(int),
)  # fmt: skip


@functools.lru_cache(maxsize=None)
def looked_up_by_methods_of(
    types_made: tuple[Callable[[], object], ...],
) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for make in types_made:
        for name in dir(make()):
            if not name.startswith("__"):
                found.setdefault(name, set()).update(
                    record(_method_of_new_object(make, name))
                )
    return {name: names for name, names in found.items() if names}


# ---- one callable ----


def record_result(
    function_returning: Callable[[Callable[[], object]], object],
) -> set[str]:
    """What is looked up on the objects that a function returns, which the argument uses."""
    names: set[str] = set()
    with _no_output():
        function_returning(lambda: Recorder(names))
    return {name for name in names if not is_special(name)}


def looked_up_by_source(module_name: str, name: str) -> tuple[set[str], list[str]]:
    """The names that a function or class can look up, by its source, and why ANY_NAME is among them."""
    module = module_named(module_name)
    if module is None:
        return set(), []
    flow = Flow(module)
    found, in_c = flow.member(module_name, name)
    names = {looked_up for path in in_c for looked_up in looked_up_when_run(path)}
    for holder, node in found:
        functions = (
            flow.construct(holder, node)
            if isinstance(node, ast.ClassDef)
            else [(holder, node)]
        )
        for function_module, function in functions:
            a = function.args
            positional = [*a.posonlyargs, *a.args]
            is_static = any(
                getattr(d, "id", "") == "staticmethod" for d in function.decorator_list
            )
            if function in function_module.class_of and not is_static:
                positional = positional[1:]
            flow.give(
                function_module,
                function,
                [*positional, *a.kwonlyargs, *filter(None, (a.vararg, a.kwarg))],
            )
    return names | flow.run(), flow.why
