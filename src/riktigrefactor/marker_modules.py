"""Whether a module that a project keeps its marker in, such as `shop/_override.py`, only defines it, on each version of
Python that the project accepts, so that one more file can import it.

Such a module runs in one more place then, or earlier. So everything that it may do is listed here, and anything else is a
reason to refuse. In particular it imports no other file of the workspace, so that no import cycle can come of it.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterable
from typing import Tuple

from riktigrefactor.override_markers import (
    FIRST_VERSION_WITH_IT,
    SPELLING,
    only_returns_its_argument,
)
from riktigrefactor.workspace import SourceFile

Version = Tuple[int, int]
_FIRST_VERSION_WITH_POSITIONAL_ONLY_PARAMETERS = (3, 8)
_FIRST_VERSION_WITH_POSTPONED_ANNOTATIONS = (3, 7)
_FIRST_VERSION_WITH_TYPING = (3, 5)
_NAMES_THAT_TYPING_ALWAYS_HAD = {"Any", "Callable", "TypeVar"}
_TYPES_OF_PYTHON = {"object", "str", "int", "type"}
_MARKER = "a marker"


class ModuleMayDoMoreError(Exception):
    """The message says what."""


class _ImportFailsError(Exception):
    """The statement raises `ImportError`."""


def modules_loaded_by_the_module_of_a_marker(
    file: SourceFile,
    versions: Iterable[Version],
    has_typing_extensions: Callable[[Version], bool],
) -> set[str]:
    """The modules of Python, or `typing_extensions`, that running the file may load. Raises `ModuleMayDoMoreError` unless it
    certainly only defines things on each of the versions.
    """
    loaded: set[str] = set()
    for version in sorted(versions):
        if version < _FIRST_VERSION_WITH_TYPING:
            raise ModuleMayDoMoreError(f"Python {_text(version)} has no typing")
        run = _Run(file, version, has_typing_extensions)
        try:
            run.statements(file.tree.body)
        except _ImportFailsError:
            raise ModuleMayDoMoreError(
                f"{file.path} fails on Python {_text(version)}, which has no typing.{SPELLING}"
            ) from None
        loaded |= run.loaded
    return loaded


def _text(version: Version) -> str:
    return ".".join(map(str, version))


class _Run:
    """What the statements do on one version of Python."""

    def __init__(
        self,
        file: SourceFile,
        version: Version,
        has_typing_extensions: Callable[[Version], bool],
    ) -> None:
        self.file = file
        self.version = version
        self.has_typing_extensions = has_typing_extensions
        self.loaded: set[str] = set()
        self.meanings: dict[str, str] = {}
        """What the names bound so far are, such as `typing.Any`."""

    def statements(self, statements: list[ast.stmt]) -> None:
        for statement in statements:
            self._statement(statement)

    def _statement(self, statement: ast.stmt) -> None:
        if isinstance(statement, ast.Pass) or (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
        ):
            return
        if isinstance(statement, ast.Import):
            self._import(statement)
        elif isinstance(statement, ast.ImportFrom):
            self._import_from(statement)
        elif isinstance(statement, ast.FunctionDef):
            self._function(statement)
        elif isinstance(statement, ast.Assign):
            self._assignment(statement)
        elif isinstance(statement, ast.If):
            self._if(statement)
        elif isinstance(statement, ast.Try):
            self._try(statement)
        else:
            raise self._may_do_more(statement)

    def _may_do_more(self, node: ast.AST) -> ModuleMayDoMoreError:
        line = self.file.location_of_node(node).start.line
        return ModuleMayDoMoreError(
            f"line {line} of {self.file.path} is not known to do nothing else"
        )

    # ---- imports -----------------------------------------------------------------------------------------------

    def _import(self, statement: ast.Import) -> None:
        for alias in statement.names:
            if alias.name not in ("sys", "typing") or getattr(
                statement, "is_lazy", False
            ):
                raise self._may_do_more(statement)
            self.loaded.add(alias.name)
            self.meanings[alias.asname or alias.name] = alias.name

    def _import_from(self, statement: ast.ImportFrom) -> None:
        module = "" if statement.level else statement.module
        names = {alias.name for alias in statement.names}
        if getattr(statement, "is_lazy", False):
            raise self._may_do_more(statement)
        if module == "__future__":
            if (
                names != {"annotations"}
                or self.version < _FIRST_VERSION_WITH_POSTPONED_ANNOTATIONS
            ):
                raise self._may_do_more(statement)
            return
        if module == "typing":
            if not all(
                name == "TYPE_CHECKING"
                or name == SPELLING
                or name in _NAMES_THAT_TYPING_ALWAYS_HAD
                for name in names
            ):
                raise self._may_do_more(statement)
            self.loaded.add(module)
            if SPELLING in names and self.version < FIRST_VERSION_WITH_IT:
                raise _ImportFailsError
        elif module == "typing_extensions" and names == {SPELLING}:
            if not self.has_typing_extensions(self.version):
                raise ModuleMayDoMoreError(
                    f"{self.file.path} needs typing_extensions on Python {_text(self.version)}, and the project does not "
                    "declare that it always has 4.4 or later there"
                )
            self.loaded.add(module)
        else:
            raise self._may_do_more(statement)
        for alias in statement.names:
            self.meanings[alias.asname or alias.name] = (
                _MARKER if alias.name == SPELLING else f"typing.{alias.name}"
            )

    # ---- branches ----------------------------------------------------------------------------------------------

    def _if(self, statement: ast.If) -> None:
        is_true = self._is_true(statement.test)
        never_runs = statement.orelse if is_true else statement.body
        if not all(_is_syntax_of_every_version(one) for one in never_runs):
            raise self._may_do_more(statement)
        self.statements(statement.body if is_true else statement.orelse)

    def _is_true(self, test: ast.expr) -> bool:
        if self._meaning(test) == "typing.TYPE_CHECKING":
            return False
        if (
            isinstance(test, ast.Compare)
            and self._meaning(test.left) == "sys.version_info"
            and len(test.ops) == 1
            and isinstance(test.ops[0], (ast.GtE, ast.Lt))
        ):
            limit = _numbers(test.comparators[0])
            if limit is not None:
                return (self.version >= limit) == isinstance(test.ops[0], ast.GtE)
        raise self._may_do_more(test)

    def _meaning(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return self.meanings.get(node.id)
        if isinstance(node, ast.Attribute):
            of_value = self._meaning(node.value)
            return None if of_value is None else f"{of_value}.{node.attr}"
        return None

    def _try(self, statement: ast.Try) -> None:
        """`try:` with one import, and `except ImportError:`."""
        if len(statement.body) != 1 or len(statement.handlers) != 1:
            raise self._may_do_more(statement)
        [attempt], [handler] = statement.body, statement.handlers
        if (
            not isinstance(attempt, ast.ImportFrom)
            or statement.orelse
            or statement.finalbody
        ):
            raise self._may_do_more(statement)
        if (
            not isinstance(handler.type, ast.Name)
            or handler.type.id != "ImportError"
            or "ImportError" in self.meanings
            or handler.name is not None
        ):
            raise self._may_do_more(handler)
        if attempt.module == "typing_extensions" and not self.has_typing_extensions(
            self.version
        ):
            self._try_what_may_be_installed(attempt, handler.body)
            return
        try:
            self._import_from(attempt)
        except _ImportFailsError:
            self.statements(handler.body)
            return
        if not all(_is_syntax_of_every_version(one) for one in handler.body):
            raise self._may_do_more(handler)

    def _try_what_may_be_installed(
        self, attempt: ast.ImportFrom, otherwise: list[ast.stmt]
    ) -> None:
        """Both must work, and only what both bind alike is known afterwards."""
        before = dict(self.meanings)
        self.statements(otherwise)
        without_it, self.meanings = self.meanings, before
        certainly_has_it, self.has_typing_extensions = (
            self.has_typing_extensions,
            lambda version: True,
        )
        self._import_from(attempt)
        self.has_typing_extensions = certainly_has_it
        self.meanings = {
            name: meaning
            for name, meaning in self.meanings.items()
            if without_it.get(name) == meaning
        }

    # ---- definitions -------------------------------------------------------------------------------------------

    def _function(self, function: ast.FunctionDef) -> None:
        arguments = function.args
        positional_only = getattr(arguments, "posonlyargs", [])
        types = [
            argument.annotation for argument in [*positional_only, *arguments.args]
        ]
        types.append(function.returns)
        if (
            not only_returns_its_argument(function)
            or function.name.startswith("__")
            or arguments.defaults
            or getattr(function, "type_params", None)
            or not all(one is None or self._is_type(one) for one in types)
            or (
                positional_only
                and self.version < _FIRST_VERSION_WITH_POSITIONAL_ONLY_PARAMETERS
            )
        ):
            raise self._may_do_more(function)
        self.meanings[function.name] = _MARKER

    def _assignment(self, statement: ast.Assign) -> None:
        """`__all__ = [...]`, and `F = TypeVar("F", bound=Callable[..., Any])`."""
        [target, *others] = statement.targets
        value = statement.value
        if others or not isinstance(target, ast.Name):
            raise self._may_do_more(statement)
        if target.id == "__all__":
            if not isinstance(value, (ast.List, ast.Tuple)) or not all(
                isinstance(one, ast.Constant) and isinstance(one.value, str)
                for one in value.elts
            ):
                raise self._may_do_more(statement)
            return
        if (
            not isinstance(value, ast.Call)
            or self._meaning(value.func) != "typing.TypeVar"
            or len(value.args) != 1
            or not isinstance(value.args[0], ast.Constant)
            or value.args[0].value != target.id
            or [keyword.arg for keyword in value.keywords] not in ([], ["bound"])
            or not all(
                self._is_type(keyword.value)
                and not isinstance(keyword.value, ast.Constant)
                for keyword in value.keywords
            )
            or target.id.startswith("__")
        ):
            raise self._may_do_more(statement)
        self.meanings[target.id] = "a type variable"

    def _is_type(self, node: ast.expr) -> bool:
        """Evaluating it does nothing else, and cannot fail."""
        if isinstance(node, ast.Constant):
            return node.value is None or isinstance(node.value, str)
        meaning = self._meaning(node)
        if meaning in ("typing.Any", "typing.Callable", "a type variable"):
            return True
        if isinstance(node, ast.Name):
            return node.id in _TYPES_OF_PYTHON and node.id not in self.meanings
        if (
            not isinstance(node, ast.Subscript)
            or self._meaning(node.value) != "typing.Callable"
            or not isinstance(node.slice, ast.Tuple)
            or len(node.slice.elts) != 2
        ):
            return False
        [parameters, result] = node.slice.elts
        is_any_parameters = (
            isinstance(parameters, ast.Constant) and parameters.value is Ellipsis
        )
        return self._is_type_in_a_type(result) and (
            is_any_parameters
            or (
                isinstance(parameters, ast.List)
                and all(map(self._is_type_in_a_type, parameters.elts))
            )
        )

    def _is_type_in_a_type(self, node: ast.expr) -> bool:
        """There `typing` compiles a string at once, which can fail."""
        is_text = isinstance(node, ast.Constant) and node.value is not None
        return not is_text and self._is_type(node)


def _is_syntax_of_every_version(statement: ast.stmt) -> bool:
    """Python must also be able to compile what never runs. Only what such modules have is known."""
    if isinstance(statement, (ast.Import, ast.ImportFrom)):
        return not getattr(statement, "is_lazy", False)
    if isinstance(statement, ast.FunctionDef):
        return (
            only_returns_its_argument(statement)
            and not getattr(statement.args, "posonlyargs", [])
            and not getattr(statement, "type_params", None)
        )
    if isinstance(statement, ast.If):
        return all(
            map(_is_syntax_of_every_version, [*statement.body, *statement.orelse])
        ) and all(
            isinstance(
                node,
                (
                    ast.Name,
                    ast.Attribute,
                    ast.Compare,
                    ast.Tuple,
                    ast.Constant,
                    ast.cmpop,
                    ast.expr_context,
                ),
            )
            for node in ast.walk(statement.test)
        )
    return isinstance(statement, ast.Pass)


def _numbers(node: ast.expr) -> tuple[int, ...] | None:
    """`(3, 12)` or `(3,)`."""
    if not isinstance(node, ast.Tuple) or not 1 <= len(node.elts) <= 2:
        return None
    numbers = tuple(
        one.value
        for one in node.elts
        if isinstance(one, ast.Constant) and type(one.value) is int
    )
    return numbers if len(numbers) == len(node.elts) else None
