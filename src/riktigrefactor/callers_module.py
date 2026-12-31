"""Functions of Python that ask which module calls them.

`namedtuple` and its relatives record it in the class that they make, by which pickle and `typing.get_type_hints` find
that class, and `importlib.resources.files()` reads the files of its package. They take it from the `__module__` of the
function that calls them, so code that moves to another function or module can get another answer.

`tests/test_callers_module.py` checks that every module of the standard library that asks is listed here.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.suspect_calls import stored_suspect_that_it_may_call, uses_at
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.workspace import SourceFile

MODULES_THAT_ASK = frozenset(
    {"collections", "dataclasses", "doctest", "enum", "importlib.resources", "typing"}
)
"""`builtins.sentinel` and the type variables of `typing` ask from C."""

_NAMES_OF_TYPING = (
    "NamedTuple",
    "NewType",
    "ParamSpec",
    "TypeAliasType",
    "TypeVar",
    "TypeVarTuple",
    "TypedDict",
)
FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS = SuspectPaths(
    "builtins.sentinel",
    "collections.namedtuple",
    "dataclasses.make_dataclass",
    "doctest.testmod",
    "enum.Enum",
    "enum.Flag",
    "enum.IntEnum",
    "enum.IntFlag",
    "enum.ReprEnum",
    "enum.StrEnum",
    "importlib.resources.files",
    *(f"typing.{name}" for name in _NAMES_OF_TYPING),
    *(f"typing_extensions.{name}" for name in _NAMES_OF_TYPING),
)


def call_that_asks_which_module_calls(
    context: AnalyzedWorkspace, file: SourceFile, nodes: Iterable[ast.AST]
) -> tuple[str, ast.AST] | None:
    """The first call among the nodes of one of these functions, or of what may hold one, with its name for a message.

    A class that the workspace bases on `Enum` and calls with the names of members is not found.
    """
    for node in nodes:
        for use in uses_at(context, node, FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS):
            if use.call is not None:
                return use.description.rstrip(","), node
        if isinstance(node, ast.Call):
            stored = stored_suspect_that_it_may_call(
                context, file, node, FUNCTIONS_THAT_ASK_WHICH_MODULE_CALLS
            )
            if stored is not None:
                return stored.description.rstrip(","), node
    return None
