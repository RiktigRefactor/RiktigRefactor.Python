"""Names that unittest looks up by spelling, and what Rename says about the names that pytest looks up.

unittest is in the standard library, so a refactoring refuses to change what it finds by a name. pytest is a framework like
any other: changing a name that it looks up is accepted, and Rename reports it with the warning `framework-may-use`.
"""

from __future__ import annotations

import ast
import fnmatch
from collections.abc import Iterator

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.protocol import Location, RefactoringWarning
from riktigrefactor.semantics import OccurrenceRole, ScopeKind, Symbol
from riktigrefactor.source_files import NamesOfTests
from riktigrefactor.syntax_trees import spelled_in
from riktigrefactor.workspace import SourceFile

FRAMEWORK_MAY_USE_WARNING = "framework-may-use"

_NAMES_UNITTEST_LOOKS_UP_IN_A_MODULE = frozenset(
    ["load_tests", "setUpModule", "tearDownModule"]
)
_NAMES_PYTEST_LOOKS_UP = frozenset(
    [
        "setup_module",
        "teardown_module",
        "setup_function",
        "teardown_function",
        "collect_ignore",
        "collect_ignore_glob",
    ]
)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def role_of_a_module_global(name: str) -> str | None:
    """Why unittest would use a global of a module because of its name alone."""
    if name in _NAMES_UNITTEST_LOOKS_UP_IN_A_MODULE:
        return f"unittest finds a function of a module by its name, as {name}"
    return None


def warnings_about_names_of_pytest(
    context: AnalyzedWorkspace, symbols: set[Symbol], new_name: str
) -> Iterator[RefactoringWarning]:
    """What pytest finds, or stops finding, after the rename: by default it collects `test*` functions and `Test*`
    classes, calls hooks and xunit-style setup by name, and passes a fixture to each parameter with its name.
    """
    for symbol in sorted(symbols, key=lambda symbol: (symbol.module, symbol.name)):
        for occurrence in context.bindings.binding_occurrences_of(symbol):
            file = context.file(occurrence.file)
            location = file.location_of_offsets(
                occurrence.start_offset, occurrence.end_offset
            )
            if occurrence.role is OccurrenceRole.PARAMETER:
                if _pytest_passes_arguments_by_name(context, file, occurrence.node):
                    yield RefactoringWarning(
                        FRAMEWORK_MAY_USE_WARNING,
                        f"pytest passes {symbol.name} by its name, as a fixture or an argument of parametrize, "
                        f"which is not renamed; it will look for {new_name} instead.",
                        location,
                    )
            elif symbol.is_module_global and occurrence.scope.kind is ScopeKind.MODULE:
                yield from _warnings_about_what_is_collected(
                    context, occurrence.node, symbol.name, new_name, location
                )
                if isinstance(occurrence.node, _FUNCTIONS):
                    yield from _warnings_about_a_fixture(
                        context, occurrence.node, new_name, location
                    )


def _warnings_about_what_is_collected(
    context: AnalyzedWorkspace,
    node: ast.AST,
    name: str,
    new_name: str,
    location: Location,
) -> Iterator[RefactoringWarning]:
    for names_of_tests in context.workspace.names_of_tests:
        old_role = _role_for_pytest(name, node, names_of_tests)
        new_role = _role_for_pytest(new_name, node, names_of_tests)
        if old_role != new_role:
            break
    else:
        return
    if old_role is not None:
        yield RefactoringWarning(
            FRAMEWORK_MAY_USE_WARNING,
            f"pytest will no longer find {name} by its name, {old_role}.",
            location,
        )
    if new_role is not None:
        yield RefactoringWarning(
            FRAMEWORK_MAY_USE_WARNING,
            f"pytest will now find {new_name} by its name, {new_role}.",
            location,
        )


_METHODS_PYTEST_LOOKS_UP = frozenset(
    [
        "setup",
        "setup_class",
        "setup_method",
        "teardown",
        "teardown_class",
        "teardown_method",
    ]
)


def warnings_about_methods_of_pytest(
    context: AnalyzedWorkspace,
    methods: list[
        tuple[SourceFile, ast.ClassDef, ast.FunctionDef | ast.AsyncFunctionDef]
    ],
    class_names: list[str],
    new_name: str,
) -> Iterator[RefactoringWarning]:
    """As warnings_about_names_of_pytest, for the methods that are renamed together; `class_names` are those of all the
    classes that have or inherit one of them.
    """
    for names_of_tests in context.workspace.names_of_tests:
        if not any(_matches(name, names_of_tests.classes) for name in class_names):
            continue
        found = [
            (file, class_node, method, name, change)
            for file, class_node, method in methods
            for name, other, change in (
                (method.name, new_name, "no longer"),
                (new_name, method.name, "now"),
            )
            if name in _METHODS_PYTEST_LOOKS_UP
            or (
                _matches(name, names_of_tests.functions)
                and not _matches(other, names_of_tests.functions)
            )
        ]
        for file, class_node, method, name, change in found:
            yield RefactoringWarning(
                FRAMEWORK_MAY_USE_WARNING,
                f"pytest will {change} find {class_node.name}.{name} by its name.",
                file.location_of_node(method),
            )
        if found:
            return


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    return any(
        name.startswith(pattern)
        or (any(c in pattern for c in "*?[") and fnmatch.fnmatchcase(name, pattern))
        for pattern in patterns
    )


def _role_for_pytest(
    name: str, node: ast.AST, names_of_tests: NamesOfTests
) -> str | None:
    if name in _NAMES_PYTEST_LOOKS_UP or name.startswith("pytest"):
        return f"as {name}"
    if _matches(name, names_of_tests.functions) and isinstance(
        node, (*_FUNCTIONS, ast.alias)
    ):
        return "as a test"
    is_a_class = isinstance(node, (ast.ClassDef, ast.alias))
    if (
        _matches(name, names_of_tests.classes)
        and is_a_class
        and not _is_based_on_test_case(node)
    ):
        return "as a test class"
    return None


def _is_based_on_test_case(node: ast.AST) -> bool:
    """pytest collects a class based on `unittest.TestCase` whatever its name is."""
    return any(
        "TestCase" in name
        for base in getattr(node, "bases", [])
        for name in spelled_in(base)
    )


def why_pytest_may_use_an_import(
    context: AnalyzedWorkspace, symbol: Symbol
) -> str | None:
    """pytest runs a test, and finds a hook or a fixture, that a module only imports."""
    definitions = [
        binding.node
        for origin in context.bindings.possible_origins_of(symbol)
        for binding in context.bindings.binding_occurrences_of(origin)
        if binding.role is OccurrenceRole.DEFINITION
    ]
    if any(
        isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and _spells_fixture(d)
        for d in definitions
    ):
        return "as a fixture"
    return next(
        filter(
            None,
            (
                _role_for_pytest(symbol.name, definition, names)
                for definition in definitions
                for names in context.workspace.names_of_tests
            ),
        ),
        None,
    )


def _warnings_about_a_fixture(
    context: AnalyzedWorkspace,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    new_name: str,
    location: Location,
) -> Iterator[RefactoringWarning]:
    if not function.decorator_list:
        return
    users = [
        file.location_of_offsets(
            file.start_offset(node), file.start_offset(node) + len(function.name)
        )
        for file in context.workspace.files.values()
        for node in ast.walk(file.tree)
        if isinstance(node, ast.arg)
        and node.arg == function.name
        and _pytest_passes_arguments_by_name(context, file, node)
    ]
    if users or _spells_fixture(function):
        yield RefactoringWarning(
            FRAMEWORK_MAY_USE_WARNING,
            f"{function.name} may be a pytest fixture, which tests ask for by its name; those parameters and "
            f"strings are not renamed to {new_name}.",
            location,
        )
    for user in users:
        yield RefactoringWarning(
            FRAMEWORK_MAY_USE_WARNING,
            f"This parameter may ask pytest for the fixture {function.name}, and is not renamed.",
            user,
        )


def _spells_fixture(
    function: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> bool:
    return any(
        name.endswith("fixture")
        for decorator in function.decorator_list
        for name in spelled_in(decorator)
    )


def _pytest_passes_arguments_by_name(
    context: AnalyzedWorkspace, file: SourceFile, parameter: ast.AST
) -> bool:
    """Whether the parameter is of a test, a hook, or a fixture that is defined in a module or a class."""
    arguments = context.parents.existing_parent_of(file, parameter)
    function = context.parents.of(file, arguments)
    return isinstance(function, _FUNCTIONS) and pytest_gives_arguments_to(
        context, file, function
    )


def pytest_gives_arguments_to(
    context: AnalyzedWorkspace,
    file: SourceFile,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    """Whether it is a test, a hook, or a fixture: pytest takes a new parameter for the name of a fixture."""
    if not isinstance(context.parents.of(file, function), (ast.Module, ast.ClassDef)):
        return False
    return function.name.startswith(("test", "pytest_")) or _spells_fixture(function)
