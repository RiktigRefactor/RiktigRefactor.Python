"""The calls of `setup` of setuptools or distutils in a `setup.py`, which is only read."""

from __future__ import annotations

import ast

_MODULES_WITH_SETUP = {"setuptools", "distutils.core"}
_NAMES = {"setup", "setuptools", "distutils"}


def calls_of_setup(tree: ast.AST) -> list[ast.Call] | None:
    """None when the function may be called in another way, such as by another name or through `partial`."""
    if any(_may_give_a_name_another_meaning(node) for node in ast.walk(tree)):
        return None
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _is_setup(node.func)
    ]
    called = {id(call.func) for call in calls}
    if any(_is_setup(node) and id(node) not in called for node in ast.walk(tree)):
        return None
    return calls


def _is_setup(node: ast.AST) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "setup"
    return isinstance(node, ast.Attribute) and node.attr == "setup"


def _may_give_a_name_another_meaning(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(
            (alias.asname is not None and _is_of_setuptools(alias.name))
            or alias.asname in _NAMES
            for alias in node.names
        )
    if isinstance(node, ast.ImportFrom):
        return any(_imports_another_meaning(node.module, alias) for alias in node.names)
    if isinstance(node, ast.Name):
        return node.id in _NAMES and not isinstance(node.ctx, ast.Load)
    if isinstance(node, ast.Attribute):
        return node.attr in _NAMES and not _is_read_from_a_known_module(node)
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name in _NAMES
    if isinstance(node, ast.arg):
        return node.arg in _NAMES
    if isinstance(node, ast.ExceptHandler):
        return node.name in _NAMES
    return False


def _is_of_setuptools(module: str) -> bool:
    return module.split(".", maxsplit=1)[0] in ("setuptools", "distutils")


def _imports_another_meaning(module: str | None, alias: ast.alias) -> bool:
    name = alias.asname or alias.name
    if alias.name == "setup" or name in _NAMES:
        return module not in _MODULES_WITH_SETUP or alias.asname is not None
    return alias.name == "*" and module not in _MODULES_WITH_SETUP


def _is_read_from_a_known_module(node: ast.Attribute) -> bool:
    if not isinstance(node.ctx, ast.Load):
        return False
    path = node.value
    if isinstance(path, ast.Name):
        return path.id == "setuptools"
    return (
        isinstance(path, ast.Attribute)
        and path.attr == "core"
        and isinstance(path.value, ast.Name)
        and path.value.id == "distutils"
    )
