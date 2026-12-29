"""Which modules may get their `__all__`, or have it changed, other than by their own statements that name it.

A star import binds the names that `__all__` lists, so whoever follows star imports needs to know the whole list. The
binding model shows the statements of the module itself. This module finds the other routes: `lib.__all__ = [...]` and
`from lib import __all__` in any file, `globals()["__all__"]`, code in a string, and code that copies a namespace.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from riktigrefactor.name_locations import words_in_text
from riktigrefactor.names_set_by_spelling import modules_set_by_computed_names

if TYPE_CHECKING:
    from riktigrefactor.name_meanings import NameMeanings
    from riktigrefactor.protocol import Location
    from riktigrefactor.workspace import SourceFile

_NAME = "__all__"
_ANY_MODULE = "*"
_FUNCTIONS_GIVING_THE_NAMESPACE_OF_THE_FILE = {"globals", "locals", "vars"}
_BUILTINS_THAT_KEEP_NO_LIST = {
    "all", "any", "dict", "enumerate", "frozenset", "len", "list", "max", "min", "print", "repr", "set", "sorted",
    "str", "tuple",
}  # fmt: skip


class DunderAllElsewhere:
    def __init__(self, meanings: NameMeanings) -> None:
        self._meanings = meanings
        self._found: dict[str, tuple[str, Location | None]] = {}
        for file in meanings.workspace.files.values():
            for module, node in self._modules_reached_in(file):
                self._found.setdefault(
                    module,
                    (f"{file.path} may set or change it", file.location_of_node(node)),
                )
        for path, text in meanings.workspace.scripts.items():
            if _NAME in words_in_text(text):
                self._found.setdefault(
                    _ANY_MODULE, (f"{path} may set or change it", None)
                )
        self._some_code_copies_names_to_an_unknown_object = any(
            _ANY_MODULE
            in modules_set_by_computed_names(file, self._modules_or_any(file))
            for file in meanings.workspace.files.values()
        )

    def why_it_may_be_set(self, module: str) -> tuple[str, Location | None] | None:
        """The code that may do it for the module, with its location when there is one."""
        found = self._found.get(module) or self._found.get(_ANY_MODULE)
        if found is not None:
            return found
        why = "code may copy it from another module, among names that it computes"
        meanings = self._meanings
        if module in meanings.modules_set_by_computed_names:
            return why, None
        if self._some_code_copies_names_to_an_unknown_object and not {
            module,
            _ANY_MODULE,
        }.isdisjoint(meanings.modules_whose_objects_code_may_change):
            return why, None
        return None

    def _modules_reached_in(self, file: SourceFile) -> Iterator[tuple[str, ast.AST]]:
        parents = {
            id(child): parent
            for parent in ast.walk(file.tree)
            for child in ast.iter_child_nodes(parent)
        }
        modules_or_any = self._modules_or_any(file)
        for node in ast.walk(file.tree):
            modules: set[str] = set()
            if isinstance(node, ast.Attribute) and node.attr == _NAME:
                if not self._is_only_read(file, node, parents):
                    modules = modules_or_any(node.value)
            elif isinstance(node, ast.ImportFrom):
                if any(alias.name == _NAME for alias in node.names):
                    modules = {_ANY_MODULE}
            elif (
                isinstance(node, ast.keyword) and node.arg == _NAME
            ) or _NAME in getattr(node, "kwd_attrs", ()):
                modules = {_ANY_MODULE}
            elif _is_a_string_with_the_name(node, parents):
                modules = self._modules_reached_by_string(file, node, parents)
            for module in modules:
                yield module, node

    def _modules_reached_by_string(
        self, file: SourceFile, string: ast.AST, parents: dict[int, ast.AST]
    ) -> set[str]:
        user = parents[id(string)]
        if isinstance(user, ast.Subscript) and user.slice is string:
            namespace = user.value
            is_of_the_file = (
                isinstance(namespace, ast.Call)
                and isinstance(namespace.func, ast.Name)
                and namespace.func.id in _FUNCTIONS_GIVING_THE_NAMESPACE_OF_THE_FILE
                and not namespace.args
            )
            if is_of_the_file:
                if self._is_only_read(file, user, parents):
                    return set()
                return {file.module_key}
        if isinstance(user, ast.Call) and len(user.args) > 1 and user.args[1] is string:
            if self._is_builtin(file, user.func, {"hasattr"}):
                return set()
            if self._is_builtin(file, user.func, {"getattr"}) and self._is_only_read(
                file, user, parents
            ):
                return set()
        return {_ANY_MODULE}

    def _modules_or_any(self, file: SourceFile) -> Callable[[ast.AST], set[str]]:
        def modules(expression: ast.AST) -> set[str]:
            if isinstance(expression, ast.Name) and expression.id in ("self", "cls"):
                return set()
            meaning = self._meanings.of_expression(file, expression)
            found = {
                symbol.module for symbol in meaning.possible if symbol.kind == "module"
            }
            is_a_module_or_known_to_be_none_of_the_workspace = all(
                symbol.kind == "module"
                or (symbol.kind == "external" and not symbol.name)
                for symbol in meaning.possible
            )
            if meaning.is_open or not is_a_module_or_known_to_be_none_of_the_workspace:
                found.add(_ANY_MODULE)
            return found

        return modules

    def _is_only_read(
        self, file: SourceFile, node: ast.AST, parents: dict[int, ast.AST]
    ) -> bool:
        """Whether the code around the list goes through it or copies it, so that nothing can change it later."""
        if not isinstance(getattr(node, "ctx", ast.Load()), ast.Load):
            return False
        user = parents[id(node)]
        if isinstance(user, (ast.For, ast.comprehension)):
            return user.iter is node
        if isinstance(user, (ast.Compare, ast.Starred, ast.Expr)):
            return True
        if isinstance(user, ast.Call) and node in user.args:
            return self._is_builtin(file, user.func, _BUILTINS_THAT_KEEP_NO_LIST)
        return False

    def _is_builtin(self, file: SourceFile, node: ast.AST, names: set[str]) -> bool:
        certain = self._meanings.of_expression(file, node).certain
        return certain is not None and (
            certain.kind == "builtin" and certain.name in names
        )


def _is_a_string_with_the_name(node: ast.AST, parents: dict[int, ast.AST]) -> bool:
    """Not one that is a whole statement, such as a docstring, unless it holds examples that doctest may run."""
    if not isinstance(node, ast.Constant) or not isinstance(node.value, (str, bytes)):
        return False
    text = node.value
    if isinstance(text, bytes):
        text = text.decode("latin-1")
    may_be_spelled_in_another_way = not text.isascii() or "\\" in text
    if _NAME not in text and not may_be_spelled_in_another_way:
        return False
    if _NAME not in words_in_text(text):
        return False
    return not isinstance(parents[id(node)], ast.Expr) or ">>>" in text
