"""What in the source of a standard module could look up a name on an object, or hand out a class, a function or a frame.

This finds candidates for `HARMLESS_STANDARD_MODULES` in `reflection.py`, and shows a person what to read. A module with
none of this can only pass on what it gets. A module that is written in C has no source to read.
"""

from __future__ import annotations

import ast

_BUILTINS = {
    "__import__", "compile", "delattr", "dir", "eval", "exec", "getattr", "globals", "hasattr", "locals", "setattr",
    "vars"
}  # fmt: skip
_TAKING_A_NAME = {"delattr", "getattr", "hasattr", "setattr"}
_ATTRIBUTES = {
    "__code__", "__closure__", "__dict__", "__func__", "__globals__", "__mro__", "__self__", "__subclasses__",
    "__wrapped__", "_getframe", "attrgetter", "currentframe", "exc_info", "f_back", "f_globals", "f_locals",
    "find_class", "getmembers", "import_module", "load_module", "methodcaller", "modules", "settrace", "setprofile",
    "tb_frame"
}  # fmt: skip
_MODULES = {
    "_pickle", "bdb", "builtins", "code", "copyreg", "ctypes", "gc", "imp", "importlib", "inspect", "marshal", "pdb",
    "pickle", "pkgutil", "pydoc", "runpy", "shelve", "zipimport"
}  # fmt: skip


def reflection_in(source: str) -> list[str]:
    """Each construct once: `getattr(..., name)` with a computed name, `exec`, `import inspect`, and the like."""
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            has_literal_name = len(node.args) > 1 and isinstance(
                getattr(node.args[1], "value", getattr(node.args[1], "s", None)), str
            )
            if name in _BUILTINS and not (name in _TAKING_A_NAME and has_literal_name):
                found.add(name)
        elif isinstance(node, ast.Attribute) and node.attr in _ATTRIBUTES:
            found.add(f".{node.attr}")
        elif isinstance(node, ast.Import):
            found.update(
                f"import {alias.name}"
                for alias in node.names
                if alias.name.partition(".")[0] in _MODULES
            )
        elif (
            isinstance(node, ast.ImportFrom)
            and not node.level
            and (node.module or "").partition(".")[0] in _MODULES
        ):
            found.add(f"import {node.module}")
    return sorted(found)
