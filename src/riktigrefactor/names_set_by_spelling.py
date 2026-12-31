"""Finds code that may set a global of a module by its spelling: `globals()["x"] = ...`, `setattr(module, name, ...)`."""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable

from riktigrefactor.uses_of_paths import SuspectPaths, Use
from riktigrefactor.workspace import SourceFile

_WORDS_OF_NAMESPACES = ("globals", "vars", "locals", "__dict__", "setattr", "delattr")
_FUNCTIONS_THAT_SET_OR_DELETE = {"setattr", "delattr"}
_FUNCTIONS_THAT_SET_A_NAME = {
    "setattr", "delattr", "__setattr__", "__delattr__", "object", "multiple", "setitem", "delitem", "update", "setdefault", "pop",
    "dict",  # `mock.patch.dict(namespace, x=...)` and `namespace |= dict(x=...)`
}  # fmt: skip
_METHODS_THAT_ONLY_READ_A_DICT = {
    "get",
    "keys",
    "items",
    "values",
    "copy",
    "__contains__",
    "__getitem__",
}
_BUILTINS_THAT_ONLY_READ_A_DICT = {
    "dict",
    "len",
    "sorted",
    "list",
    "set",
    "print",
    "eval",
    "exec",
    "iter",
    "bool",
}


def names_that_code_sets_by_name(files: Iterable[SourceFile]) -> set[str]:
    """The `x` of `unknown.x = ...`, `setattr(unknown, "x", ...)`, `unknown["x"] = ...`, `unknown.update(x=...)`, and
    `dict(x=...)`, which may be merged into a namespace.
    """
    found: set[str] = set()
    for file in files:
        for node in ast.walk(file.tree):
            if isinstance(node, ast.Attribute) and not isinstance(node.ctx, ast.Load):
                if not (
                    isinstance(node.value, ast.Name)
                    and node.value.id in ("self", "cls")
                ):
                    found.add(node.attr)
            elif isinstance(node, ast.Subscript) and not isinstance(node.ctx, ast.Load):
                found |= _strings([node.slice])
            elif (
                isinstance(node, ast.Call)
                and _name_of(node.func) in _FUNCTIONS_THAT_SET_A_NAME
            ):
                found |= _strings(node.args)
                found |= {
                    keyword.arg for keyword in node.keywords if keyword.arg is not None
                }
    return found


def names_given_to_calls(files: Iterable[SourceFile]) -> set[str]:
    """Strings that a call gets, such as the second argument of `replace(module, "x", value)`, which can set that name."""
    return {
        name
        for file in files
        for node in ast.walk(file.tree)
        if isinstance(node, ast.Call)
        for name in _strings(
            [*node.args, *(keyword.value for keyword in node.keywords)]
        )
    }


def _strings(nodes: Iterable[ast.AST]) -> set[str]:
    """The strings among the nodes, and in displays among them, such as `{"x": 1}`."""
    return {
        inner.value
        for node in nodes
        if isinstance(node, (ast.Constant, ast.List, ast.Tuple, ast.Set, ast.Dict))
        for inner in ast.walk(node)
        if isinstance(inner, ast.Constant) and isinstance(inner.value, str)
    }


def _name_of(function: ast.expr) -> str | None:
    return (
        function.id
        if isinstance(function, ast.Name)
        else getattr(function, "attr", None)
    )


def modules_set_by_computed_names(
    file: SourceFile, modules_named_by: Callable[[ast.AST], set[str]]
) -> set[str]:
    """Modules whose namespace the file changes with names that it does not spell, or may, as it keeps the namespace."""
    if not any(word in file.text for word in _WORDS_OF_NAMESPACES):
        return set()
    found: set[str] = set()
    parents = {
        id(child): parent
        for parent in ast.walk(file.tree)
        for child in ast.iter_child_nodes(parent)
    }
    for node in ast.walk(file.tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCTIONS_THAT_SET_OR_DELETE
        ):
            if len(node.args) > 1 and not isinstance(node.args[1], ast.Constant):
                found |= modules_named_by(node.args[0])
            continue
        modules = _modules_whose_namespace_it_is(file, node, parents, modules_named_by)
        if modules and not _spells_what_it_sets(node, parents):
            found |= modules
    return found


BUILTINS_SETTING_NAMES = SuspectPaths(
    "builtins.delattr",
    "builtins.globals",
    "builtins.locals",
    "builtins.setattr",
    "builtins.vars",
)


def modules_whose_names_a_use_computes(
    use: Use,
    modules_named_by: Callable[[ast.AST], set[str]],
    modules_used_as_values: set[str],
) -> set[str]:
    """As modules_set_by_computed_names, for a use of one of the builtins above by any name."""
    own_module = {use.file.module_key}
    sets_an_attribute = use.path in ("builtins.delattr", "builtins.setattr")
    if use.call is None:
        if sets_an_attribute or _is_an_argument(use):
            return modules_used_as_values
        return modules_used_as_values | own_module
    arguments = use.call.args
    if sets_an_attribute:
        is_computed = len(arguments) < 2 or not isinstance(arguments[1], ast.Constant)
        return modules_named_by(arguments[0]) if is_computed and arguments else set()
    parents = {
        id(child): parent
        for parent in ast.walk(use.file.tree)
        for child in ast.iter_child_nodes(parent)
    }
    if _spells_what_it_sets(use.call, parents):
        return set()
    if arguments:
        return modules_named_by(arguments[0])
    gives_the_globals = use.path == "builtins.globals"
    if gives_the_globals or _runs_in_the_module(use.call, parents):
        return own_module
    return set()


def _is_an_argument(use: Use) -> bool:
    """`json.dumps(order, default=vars)`: a function that gets it sees its own variables with it, and no global."""
    return use.path != "builtins.globals" and any(
        use.node is argument
        for call in ast.walk(use.file.tree)
        if isinstance(call, ast.Call)
        for argument in (*call.args, *(keyword.value for keyword in call.keywords))
    )


def _modules_whose_namespace_it_is(
    file: SourceFile,
    node: ast.AST,
    parents: dict[int, ast.AST],
    modules_named_by: Callable[[ast.AST], set[str]],
) -> set[str]:
    if isinstance(node, ast.Attribute) and node.attr == "__dict__":
        return modules_named_by(node.value)
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
        return set()
    if node.func.id == "vars" and node.args:
        return modules_named_by(node.args[0])
    if node.func.id == "globals" or (
        node.func.id in ("vars", "locals") and _runs_in_the_module(node, parents)
    ):
        return {file.module_key}
    return set()


def _runs_in_the_module(node: ast.AST, parents: dict[int, ast.AST]) -> bool:
    while id(node) in parents:
        node = parents[id(node)]
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
        ):
            return False
    return True


def _spells_what_it_sets(namespace: ast.AST, parents: dict[int, ast.AST]) -> bool:
    """Whether the code around the namespace only reads it, or sets a name that is written there."""
    parent = parents[id(namespace)]
    if isinstance(parent, ast.Subscript) and parent.value is namespace:
        return isinstance(parent.ctx, ast.Load) or isinstance(
            parent.slice, ast.Constant
        )
    if isinstance(parent, (ast.Compare, ast.Expr)):
        return True
    if isinstance(parent, (ast.For, ast.comprehension)):
        return parent.iter is namespace
    if isinstance(parent, ast.Call):
        return (
            isinstance(parent.func, ast.Name)
            and parent.func.id in _BUILTINS_THAT_ONLY_READ_A_DICT
        )
    call = parents.get(id(parent))
    if (
        not isinstance(parent, ast.Attribute)
        or not isinstance(call, ast.Call)
        or call.func is not parent
    ):
        return False
    if parent.attr in _METHODS_THAT_ONLY_READ_A_DICT:
        return True
    if parent.attr == "update":
        return not call.args and all(
            keyword.arg is not None for keyword in call.keywords
        )
    return bool(call.args) and isinstance(call.args[0], ast.Constant)
