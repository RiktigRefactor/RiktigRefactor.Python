"""Types and patterns that look for members by name on any object.

`isinstance`, `issubclass`, and class patterns with a standard abstract class such as `AsyncGenerator`, or with a
runtime-checkable protocol, answer by the names of the members. A mapping pattern calls `get`.
"""

from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING

from riktigrefactor import newer_syntax
from riktigrefactor.names_looked_up import (
    NAMES_A_MAPPING_PATTERN_LOOKS_UP,
    NAMES_CHECKED_BY_TYPES,
)
from riktigrefactor.protocol import Location

if TYPE_CHECKING:
    from riktigrefactor.dynamic_access import AnalyzedWorkspace


def type_or_pattern_looking_for(
    context: AnalyzedWorkspace, names: set[str]
) -> tuple[str, Location] | None:
    """What in the workspace may look for one of the names on an object, as "isinstance with AsyncGenerator", and where."""
    types = {
        name
        for name, members in NAMES_CHECKED_BY_TYPES.items()
        if not names.isdisjoint(members.split())
    }
    mapping_names = names & NAMES_A_MAPPING_PATTERN_LOOKS_UP
    if not _may_register_a_class(context):
        mapping_names = set()
    for file in context.workspace.files.values() if types or mapping_names else ():
        for node in ast.walk(file.tree):
            if mapping_names and isinstance(node, newer_syntax.MatchMapping):
                return "a mapping pattern", file.location_of_node(node)
            for name in _names_spelled_by(node) & types:
                return (
                    f"isinstance or a class pattern with {name}",
                    file.location_of_node(node),
                )
    protocol = runtime_protocol_declaring(context, names)
    return (
        None
        if protocol is None
        else ("isinstance with this class (runtime_checkable)", protocol)
    )


def _may_register_a_class(context: AnalyzedWorkspace) -> bool:
    """A class without a base class is a mapping only when it is registered as one."""
    files = context.workspace.files.values()
    return any(
        "register" in name
        for file in files
        for node in ast.walk(file.tree)
        for name in _names_spelled_by(node)
    )


def _names_spelled_by(node: ast.AST) -> set[str]:
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    if isinstance(node, ast.alias):
        return {node.name.rpartition(".")[2]}
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and re.fullmatch(r"[\w.:]+", node.value)
    ):
        return {re.split(r"[.:]", node.value)[-1]}
    return set()


def runtime_protocol_declaring(
    context: AnalyzedWorkspace, names: set[str]
) -> Location | None:
    """A class that may be a runtime-checkable Protocol and declares one of the names, such as `label: str`."""
    files = context.workspace.files.values()
    if not any(
        "runtime_checkable" in _names_spelled_by(node)
        for file in files
        for node in ast.walk(file.tree)
    ):
        return None
    for file in files:
        for node in ast.walk(file.tree):
            if not isinstance(node, ast.ClassDef) or not node.bases:
                continue
            declared = {
                s.target.id
                for s in node.body
                if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name)
            }
            if names & (
                declared
                | context.bindings.module_of_file(file.path)
                .existing_scope_of(node)
                .bound_names
            ):
                return file.location_of_node(node)
    return None
