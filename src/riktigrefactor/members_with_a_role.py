"""Whether Python, its standard library, or a framework uses a global or a method because of its name.

A refactoring that adds or deletes such a member, or gives it another name, signature, or place, can change what that
code does although nothing in the workspace refers to the member. The specification calls these members with a role.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from riktigrefactor.dynamic_access import AnalyzedWorkspace
from riktigrefactor.names_checked_by_types import type_or_pattern_looking_for
from riktigrefactor.names_in_build_files import build_file_mentioning, module_spelling
from riktigrefactor.names_looked_up import NAMES_THE_LANGUAGE_LOOKS_UP
from riktigrefactor.names_of_test_frameworks import (
    pytest_name_role,
    role_of_a_module_global,
    uses_pytest,
)
from riktigrefactor.objects_given_to_libraries import where_given_to_a_library
from riktigrefactor.protocol import Location, RefusalCodes, RefusalError
from riktigrefactor.semantics import Symbol, is_dunder_name
from riktigrefactor.star_imports import globals_given_by_star_imports
from riktigrefactor.workspace import SourceFile


@dataclass(frozen=True)
class Role:
    why: str
    location: Location | None = None


def check_has_no_role(role: Role | None, name: str, location: Location) -> None:
    """Refuses a member that the refactoring deletes, moves, or gives another signature."""
    if role is not None:
        raise RefusalError(
            RefusalCodes.RUNTIME_PROTOCOL_NAME,
            f"{name} may be used because of its name: {role.why}.",
            role.location or location,
        )


def role_of_global(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> Role | None:
    """What a function, class, or other global of the file with this name does, or would do, because of its name."""
    if is_dunder_name(name):
        return Role("Python may look up a dunder name")
    why = role_of_a_module_global(name, context.workspace, file)
    if why is not None:
        return Role(why)
    return _role_in_a_build_file(context, file, name)


def check_function_has_no_role(
    context: AnalyzedWorkspace, function: Symbol, location: Location
) -> None:
    """Refuses a global that has a role where it is defined, or in a module that imports it."""
    names = {
        occurrence.symbol
        for occurrence in context.bindings.occurrences_with_origin(function)
        if occurrence.symbol.is_module_global
    }
    for name in list(names):
        names.update(globals_given_by_star_imports(context.bindings, name))
    for symbol in sorted(
        names,
        key=lambda symbol: (symbol.module, symbol.name),
    ):
        file = context.bindings.modules[symbol.module].file
        check_has_no_role(
            role_of_global(context, file, symbol.name), symbol.name, location
        )


def role_of_method(
    context: AnalyzedWorkspace, file: SourceFile, class_node: ast.ClassDef, name: str
) -> Role | None:
    """What a method of the class with this name does, or would do, because of its name."""
    if name.startswith("__"):
        return Role("Python may look up a dunder name, and mangles a private one")
    if name in NAMES_THE_LANGUAGE_LOOKS_UP:
        return Role(
            "Python looks the name up on files, generators, and mappings, as in print(file=...)"
        )
    is_configured = uses_pytest(context.workspace).collected_names_are_configured
    why = pytest_name_role(name, is_configured)
    if why is not None or name in ("setup", "teardown"):
        return Role("pytest looks the name up in test classes")
    looking = type_or_pattern_looking_for(context, {name})
    if looking is not None:
        return Role(f"{looking[0]} looks for the name", looking[1])
    given = where_given_to_a_library(context, file, class_node, {name})
    if given is not None:
        return Role(
            f"{given[0]} gets {class_node.name} or an object of it, and may look for {name} on it by name",
            given[1],
        )
    return _role_in_a_build_file(context, file, name)


def _role_in_a_build_file(
    context: AnalyzedWorkspace, file: SourceFile, name: str
) -> Role | None:
    build_file = build_file_mentioning(
        context.workspace.build_files, name, module_spelling(file)
    )
    if build_file is None:
        return None
    return Role(
        f"{build_file.path} mentions {name} and its module, so it may name it",
        build_file.location_of(name),
    )
