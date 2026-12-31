"""Tests that the program makes with the name of a method, which `unittest.TestCase` looks up: `OrderTest("test_total")`."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from typing import TYPE_CHECKING

from riktigrefactor.class_namespaces import origin_of_expression
from riktigrefactor.dynamic_access import AnalyzedWorkspace, only_leads_to_a_member
from riktigrefactor.own_scope import FUNCTIONS
from riktigrefactor.protocol import Location
from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.uses_of_paths import SuspectPaths
from riktigrefactor.workspace import SourceFile

if TYPE_CHECKING:
    from riktigrefactor.class_families import ClassFamilies

_MAIN = SuspectPaths(
    "unittest.TestProgram",
    "unittest.main",
    "unittest.main.TestProgram",
    "unittest.main.main",
)
_ARGUMENTS_OF_MAIN_WITH_NAMES = {"argv", "defaultTest"}
_POSITIONS_OF_MAIN_WITH_NAMES = slice(1, 3)


def places_that_collect_the_tests_of_a_module(
    context: AnalyzedWorkspace,
) -> Iterator[Location]:
    """Every use of `unittest.main`, which looks through the globals of the program for tests and for `load_tests`."""
    for use in context.bindings.meanings.uses_of(_MAIN):
        yield use.location


def where_test_gets_a_computed_name(
    families: ClassFamilies, family: frozenset[Symbol]
) -> Location | None:
    """Where the name is not a literal, which would show it."""
    context = families.context
    for use in context.bindings.meanings.uses_of(_MAIN):
        if use.call is None and not only_leads_to_a_member(context, use):
            return use.location
    for file in families.context.workspace.files.values():
        for call in ast.walk(file.tree):
            if isinstance(call, ast.Call) and any(
                not _shows_the_names(argument)
                for argument in _names_given(families, family, file, call)
            ):
                return file.location_of_node(call)
    return None


def _names_given(
    families: ClassFamilies, family: frozenset[Symbol], file: SourceFile, call: ast.Call
) -> Iterator[ast.expr]:
    if any(
        use.call is call for use in families.context.bindings.meanings.uses_of(_MAIN)
    ):
        yield from call.args[_POSITIONS_OF_MAIN_WITH_NAMES]
        yield from (
            keyword.value
            for keyword in call.keywords
            if keyword.arg in _ARGUMENTS_OF_MAIN_WITH_NAMES or keyword.arg is None
        )
        return
    arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
    if _calls_init(families, family, file, call):
        yield from (
            argument
            for argument in arguments
            if not _is_passed_on(families, file, call, argument)
        )
    elif _makes_a_test(families, family, file, call.func):
        yield from arguments


def _makes_a_test(
    families: ClassFamilies,
    family: frozenset[Symbol],
    file: SourceFile,
    called: ast.expr,
) -> bool:
    """`OrderTest(...)`, `cls(...)`, `type(self)(...)`; also `test(result)`, which runs a test."""
    if isinstance(called, ast.Call):
        kind = origin_of_expression(families.context, file, called.func)
        return (
            kind is not None
            and kind.kind is SymbolKind.BUILTIN
            and kind.name == "type"
            and len(called.args) == 1
        )
    return families.family_of_receiver(file, called) == family


def _calls_init(
    families: ClassFamilies, family: frozenset[Symbol], file: SourceFile, call: ast.Call
) -> bool:
    """`super().__init__(...)` and `TestCase.__init__(self, ...)`, in a class of the family."""
    if not isinstance(call.func, ast.Attribute) or call.func.attr != "__init__":
        return False
    around = families.context.parents.of(file, call)
    while around is not None:
        if any(member.node is around for member in families.members(family)):
            return True
        around = families.context.parents.of(file, around)
    return False


def _is_passed_on(
    families: ClassFamilies, file: SourceFile, call: ast.Call, argument: ast.expr
) -> bool:
    """A parameter of the `__init__` around the call: what it gets shows where the test is made, or unittest gives it."""
    if isinstance(argument, ast.Starred):
        argument = argument.value
    if not isinstance(argument, ast.Name):
        return False
    context = families.context
    around = context.parents.of(file, call)
    while around is not None and not isinstance(around, FUNCTIONS):
        around = context.parents.of(file, around)
    if getattr(around, "name", None) != "__init__":
        return False
    occurrences = context.bindings.module_of_file(file.path).occurrences_of_node(
        argument
    )
    if len(occurrences) != 1:
        return False
    bindings = context.bindings.binding_occurrences_of(occurrences[0].symbol)
    parameters = getattr(around, "args", None)
    return len(bindings) == 1 and (
        isinstance(bindings[0].node, ast.arg)
        and context.parents.of(file, bindings[0].node) is parameters
    )


def _shows_the_names(argument: ast.expr) -> bool:
    if isinstance(argument, (ast.List, ast.Tuple)):
        return all(map(_shows_the_names, argument.elts))
    return isinstance(argument, ast.Constant)
