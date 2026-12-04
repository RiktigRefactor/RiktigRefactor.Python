"""Standard-library objects that do something others can see when the last reference to them goes away.

CPython frees an object when its last variable ends. For most objects nobody notices (see docs/limitations.md), but these
remove a file, write what they buffered, or close a connection.
"""

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from riktigrefactor.semantics import ModuleBindings, SymbolKind, WorkspaceBindings

_REMOVES_ITS_FILES = "a temporary file or directory"
_CLOSES_ITS_CONNECTION = "a connection"
_WRITES_WHAT_IT_HOLDS = "a file that is written to"

_ALWAYS = {
    ("tempfile", "TemporaryDirectory"): _REMOVES_ITS_FILES,
    ("tempfile", "NamedTemporaryFile"): _REMOVES_ITS_FILES,
    ("tempfile", "TemporaryFile"): _REMOVES_ITS_FILES,
    ("tempfile", "SpooledTemporaryFile"): _REMOVES_ITS_FILES,
    ("socket", "socket"): _CLOSES_ITS_CONNECTION,
    ("socket", "create_connection"): _CLOSES_ITS_CONNECTION,
    ("socket", "create_server"): _CLOSES_ITS_CONNECTION,
    ("socket", "socketpair"): _CLOSES_ITS_CONNECTION,
    ("sqlite3", "connect"): _CLOSES_ITS_CONNECTION,
    ("urllib.request", "urlopen"): _CLOSES_ITS_CONNECTION,
    ("shelve", "open"): _WRITES_WHAT_IT_HOLDS,
}
_WHEN_OPENED_FOR_WRITING = {
    ("io", "open"),
    ("os", "fdopen"),
    ("codecs", "open"),
    ("gzip", "open"),
    ("gzip", "GzipFile"),
    ("bz2", "open"),
    ("bz2", "BZ2File"),
    ("lzma", "open"),
    ("lzma", "LZMAFile"),
    ("zipfile", "ZipFile"),
    ("tarfile", "open"),
}
_STATEMENTS_WITH_THEIR_OWN_VARIABLES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


@dataclass(frozen=True)
class KeptResource:
    names: list[ast.Name]
    """The names that the statement assigns."""


def resources_kept_in_variables(
    bindings: WorkspaceBindings, module: ModuleBindings, statements: list[ast.stmt]
) -> Iterator[tuple[KeptResource, str]]:
    """Each assignment of such an object to variables, with what the object is."""
    for node in _nodes_with_the_same_variables(statements):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            targets = [node.target]
        else:
            continue
        names = [n for target in targets for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
        for value in _parts_kept_by(node.value):
            description = _description_of_resource(bindings, module, value)
            if names and description is not None:
                yield KeptResource(names), description


def _nodes_with_the_same_variables(nodes: list[ast.stmt]) -> Iterator[ast.AST]:
    pending: list[ast.AST] = list(nodes)
    while pending:
        node = pending.pop(0)
        yield node
        if not isinstance(node, _STATEMENTS_WITH_THEIR_OWN_VARIABLES):
            pending.extend(ast.iter_child_nodes(node))


def _parts_kept_by(value: ast.expr) -> Iterator[ast.expr]:
    """The expressions whose objects the value is or holds."""
    if isinstance(value, (ast.Tuple, ast.List, ast.Set)):
        parts = value.elts
    elif isinstance(value, ast.Dict):
        parts = value.values
    elif isinstance(value, ast.IfExp):
        parts = [value.body, value.orelse]
    elif isinstance(value, ast.BoolOp):
        parts = value.values
    elif isinstance(value, (ast.NamedExpr, ast.Starred)):
        parts = [value.value]
    elif isinstance(value, (ast.ListComp, ast.SetComp)):
        parts = [value.elt]
    else:
        yield value
        return
    for part in parts:
        yield from _parts_kept_by(part)


def _description_of_resource(bindings: WorkspaceBindings, module: ModuleBindings, value: ast.expr) -> str | None:
    if not isinstance(value, ast.Call):
        return None
    for occurrence in module.occurrences_of_node(value.func):
        origin = bindings.origin_of(occurrence.symbol)
        member = (origin.module, origin.name)
        if origin.kind is SymbolKind.ATTRIBUTE:
            member = _member_of_external_module(bindings, module, value.func) or member
        elif origin.kind is SymbolKind.BUILTIN:
            member = ("io", origin.name)
        if member in _ALWAYS:
            return _ALWAYS[member]
        is_path_open = origin.kind is SymbolKind.ATTRIBUTE and origin.name == "open"
        if (member in _WHEN_OPENED_FOR_WRITING or is_path_open) and _has_a_mode_that_writes(value):
            return _WRITES_WHAT_IT_HOLDS
    return None


def _member_of_external_module(
    bindings: WorkspaceBindings, module: ModuleBindings, callee: ast.expr
) -> tuple[str, str] | None:
    """(module, member) for `tempfile.TemporaryDirectory` and `urllib.request.urlopen`."""
    path = []
    while isinstance(callee, ast.Attribute):
        path.insert(0, callee.attr)
        callee = callee.value
    for occurrence in module.occurrences_of_node(callee):
        origin = bindings.origin_of(occurrence.symbol)
        if origin.kind is SymbolKind.EXTERNAL:
            parts = [part for part in (origin.module, origin.name) if part]
            return ".".join([*parts, *path[:-1]]), path[-1]
    return None


def _has_a_mode_that_writes(call: ast.Call) -> bool:
    arguments = [*call.args[:2], *(keyword.value for keyword in call.keywords if keyword.arg == "mode")]
    if isinstance(call.func, ast.Attribute) and len(call.args) == 1 and not call.keywords:
        arguments = call.args
    return any(
        isinstance(argument, ast.Constant)
        and isinstance(argument.value, str)
        and len(argument.value) <= 4
        and set(argument.value) <= set("rwaxbt+:|gz2")
        and set(argument.value) & set("wax+")
        for argument in arguments
    )
