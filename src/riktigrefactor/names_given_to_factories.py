"""Names that an object gets as a string, as in `Point = namedtuple("Point", "x y")` or `__reduce__` that returns one.

pickle saves the object, and each object of such a class, by that string, and looks it up in the module's globals.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from collections.abc import Set as AbstractSet

from riktigrefactor import newer_syntax
from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import RefusalError
from riktigrefactor.rename_codes import RenameRefusalCodes
from riktigrefactor.semantics import Symbol

MODULES_SAVING_OBJECTS = {
    "_pickle",
    "cloudpickle",
    "copyreg",
    "dill",
    "joblib",
    "pickle",
    "shelve",
}
"""Modules whose use shows that the program may save objects."""

_MODULES_SENDING_OBJECTS = {"concurrent", "multiprocessing"}
"""Modules that pickle what goes to another process."""

_ATTRIBUTES_THAT_NAME = {"__name__", "__qualname__"}

_METHODS_THAT_NAME = {"__reduce__", "__reduce_ex__"}
"""Methods that can return the name of the global that holds the object."""


def check_no_saved_name(
    context: AnalyzedWorkspace, symbols: Iterable[Symbol], new_name: str
) -> None:
    """Refuses to rename a global whose object has the old or the new name as a string, where the workspace may pickle it."""
    globals_renamed = [symbol for symbol in symbols if symbol.is_module_global]
    if not globals_renamed or not _may_pickle(context):
        return
    old_names = {symbol.name for symbol in globals_renamed}
    for module in sorted({symbol.module for symbol in globals_renamed}):
        file = context.bindings.modules[module].file
        for node in ast.walk(file.tree):
            for string in _strings_that_name_an_object(node, old_names):
                if string.value in old_names or string.value == new_name:
                    raise RefusalError(
                        RenameRefusalCodes.STRING_NAMES_SYMBOL,
                        f"The string {string.value!r} is the name of an object here, by which pickle looks it up in "
                        "the module; strings are not rewritten.",
                        file.location_of_node(string),
                    )


def _may_pickle(context: AnalyzedWorkspace) -> bool:
    modules = MODULES_SAVING_OBJECTS | _MODULES_SENDING_OBJECTS
    return any(
        imported.partition(".")[0] in modules
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
        for imported in modules_imported_by(node)
    )


def modules_imported_by(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        return [node.module or ""]
    return []


def _strings_that_name_an_object(
    node: ast.AST, names: AbstractSet[str]
) -> Iterator[ast.Constant]:
    """The strings given to a call whose value one of the names gets, those assigned to `__name__` or `__qualname__`,
    and those that `__reduce__` returns.
    """
    if isinstance(node, ast.FunctionDef) and node.name in _METHODS_THAT_NAME:
        for part in ast.walk(node):
            if isinstance(part, ast.Return) and part.value is not None:
                yield from _strings_in(part.value)
        return
    if not isinstance(node, (ast.Assign, ast.AnnAssign, newer_syntax.NamedExpr)):
        return
    if node.value is None:
        return
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    parts = [part for target in targets for part in ast.walk(target)]
    if any(
        isinstance(part, ast.Attribute) and part.attr in _ATTRIBUTES_THAT_NAME
        for part in parts
    ):
        yield from _strings_in(node.value)
    elif any(isinstance(part, ast.Name) and part.id in names for part in parts):
        for call in ast.walk(node.value):
            if isinstance(call, ast.Call):
                for argument in [*call.args, *(k.value for k in call.keywords)]:
                    yield from _strings_in(argument)


def _strings_in(node: ast.AST) -> Iterator[ast.Constant]:
    for part in ast.walk(node):
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            yield part
