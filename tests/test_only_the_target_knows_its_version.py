"""New code asks `Target` about the Python that a workspace is checked against, which may not be the one that runs it."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import riktigrefactor

PACKAGE = Path(riktigrefactor.__file__).parent
TARGET = "target_python"

# About the Python that runs this code: what its library and its syntax trees lack.
# Only the copy for Python 3.5 and 3.6 has `older_python`.
ABOUT_THE_RUNNING_PYTHON = {
    ("convert_to_instance_method", "version_info"),
    ("f_string_positions", "version_info"),
    ("import_positions", "version_info"),
    ("names_in_build_files", "version_info"),
    ("newer_syntax", "version_info"),
    ("older_python", "version_info"),
    ("python_version", "version_info"),
    ("source_files", "version_info"),
    ("string_enum", "version_info"),
    ("syntax_trees", "version_info"),
    ("syntax_trees_before_python_3_8", "version_info"),
    ("toml_values", "version_info"),
}
# About the target, and still to move; see TODO.md. This list may only shrink.
NOT_MOVED_YET = {
    ("implicit_submodules", "version_info"),
    ("names_looked_up", "version_info"),
    ("simplify_constant_condition", "compile"),
    ("standard_library", "version_info"),
}


def _what_depends_on_the_running_python(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "version_info":
            yield "version_info"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "compile":
                yield "compile"
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = {alias.name for alias in node.names}
            names.add(getattr(node, "module", None) or "")
            yield from names & {"symtable", "version_info"}


def test_no_other_module_asks_the_running_python():
    modules = {path.stem: ast.parse(path.read_bytes()) for path in PACKAGE.glob("*.py")}
    allowed = {
        place
        for place in ABOUT_THE_RUNNING_PYTHON | NOT_MOVED_YET
        if place[0] in modules
    }

    found = {
        (module, what)
        for module, tree in modules.items()
        if module != TARGET
        for what in _what_depends_on_the_running_python(tree)
    }

    assert found == allowed
