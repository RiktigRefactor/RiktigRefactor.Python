"""Checks of the name of a new local variable that a refactoring adds to a function."""

from __future__ import annotations

import ast
import unicodedata

from riktigrefactor import newer_syntax
from riktigrefactor.protocol import RefusalError
from riktigrefactor.rename_codes import RenameRefusalCodes
from riktigrefactor.soft_keywords import is_keyword
from riktigrefactor.workspace import SourceFile


class NewLocalNameCodes:
    INVALID_IDENTIFIER = RenameRefusalCodes.INVALID_IDENTIFIER
    NAME_ALREADY_USED = "name-already-used"


def check_new_local_name(new_name: str) -> None:
    if not new_name.isidentifier() or is_keyword(new_name):
        raise RefusalError(
            NewLocalNameCodes.INVALID_IDENTIFIER,
            f"{new_name!r} is not a valid identifier.",
        )
    if unicodedata.normalize("NFKC", new_name) != new_name:
        raise RefusalError(
            NewLocalNameCodes.INVALID_IDENTIFIER,
            f"{new_name!r} is not NFKC-normalized, so Python would spell it differently.",
        )
    if new_name.startswith("__"):
        raise RefusalError(
            NewLocalNameCodes.INVALID_IDENTIFIER,
            f"{new_name!r} starts with two underscores, which Python mangles in classes or looks up by spelling.",
        )


def _names_bound_or_used_in(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for inner in ast.walk(node):
        if isinstance(inner, ast.Name):
            names.add(inner.id)
        elif isinstance(inner, ast.arg):
            names.add(inner.arg)
        elif isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(inner.name)
        elif isinstance(inner, ast.alias):
            names.add(inner.asname or inner.name.split(".")[0])
        elif isinstance(inner, (ast.Global, ast.Nonlocal)):
            names.update(inner.names)
        elif (isinstance(inner, ast.ExceptHandler) and inner.name) or (
            isinstance(inner, (newer_syntax.MatchAs, newer_syntax.MatchStar))
            and inner.name
        ):
            names.add(inner.name)
        elif isinstance(inner, newer_syntax.MatchMapping) and inner.rest:
            names.add(inner.rest)
        elif hasattr(ast, "TypeVar") and isinstance(
            inner, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)
        ):
            names.add(inner.name)
    return names


def check_name_is_unused_in_function(
    file: SourceFile, function: ast.AST, new_name: str
) -> None:
    """A new local must not capture, shadow, or merge with any name that the function or code nested in it uses."""
    names = _names_bound_or_used_in(function)
    private_names = [
        name for name in names if name.startswith("__") and not name.endswith("__")
    ]
    mangled_form_of_a_private_name = new_name.startswith("_") and any(
        new_name.endswith(name) for name in private_names
    )
    if new_name in names or mangled_form_of_a_private_name:
        raise RefusalError(
            NewLocalNameCodes.NAME_ALREADY_USED,
            f"The function already uses the name {new_name}, or a function or class inside it does; a new local "
            "with that name could change what it refers to. Choose another name.",
            file.location_of_node(function),
        )
