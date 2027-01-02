"""New code asks `Target` about the Python that a workspace is checked against, which may not be the one that runs it.

That covers its syntax, its standard library, and its builtins.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import riktigrefactor

PACKAGE = Path(riktigrefactor.__file__).parent
TARGET = "target_python"
LIBRARY_ANSWERS = {
    "library_of_the_running_python",
    "module_attributes",
    "standard_library",
}
"""The modules whose answers `Target` gives."""
MODULES_THAT_TELL_ABOUT_THE_RUNNING_PYTHON = {
    "builtins",
    "copyreg",
    "importlib",
    "inspect",
    "keyword",
    "pkgutil",
    "site",
}
"""Code that needs one of these most likely asks what the library or the builtins of the running Python have."""

# About the Python that runs this code: what its library and its syntax trees lack.
# Only the copy for Python 3.5 and 3.6 has `older_python`.
ABOUT_THE_RUNNING_PYTHON = {
    ("convert_to_instance_method", "version_info"),
    ("extract_object_from_arguments", "inspect"),  # it binds arguments of the workspace
    ("f_string_positions", "version_info"),
    ("import_positions", "version_info"),
    ("names_in_build_files", "version_info"),
    ("newer_syntax", "version_info"),
    ("older_python", "inspect"),  # it cleans docstrings for `get_docstring`
    ("older_python", "version_info"),
    ("source_files", "version_info"),
    ("string_enum", "version_info"),
    ("syntax_trees", "version_info"),
    ("syntax_trees_before_python_3_8", "version_info"),
    ("toml_values", "version_info"),
}
# About the target, and still to move; see TODO.md. This list may only shrink.
NOT_MOVED_YET = {
    ("extract_constant", "keyword"),
    ("extract_method", "keyword"),
    ("extract_object_from_arguments", "keyword"),
    ("implicit_submodules", "version_info"),
    ("independent_expressions", "keyword"),
    ("inline_function", "keyword"),
    ("make_method_static", "keyword"),
    ("move_to_module", "keyword"),
    ("names_looked_up", "version_info"),
    ("new_local_name", "keyword"),
    ("rename", "keyword"),
    ("reorder_parameters", "keyword"),
    ("simplify_constant_condition", "compile"),
    ("soft_keywords", "keyword"),
}


_ATTRIBUTES_OF_SYS = {"stdlib_module_names", "version_info"}


def _what_depends_on_the_running_python(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in _ATTRIBUTES_OF_SYS:
            yield node.attr
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("compile", "__import__"):
                yield node.func.id
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = {alias.name for alias in node.names}
            names.add(getattr(node, "module", None) or "")
            tops = {name.partition(".")[0] for name in names}
            yield from names & {"symtable", *_ATTRIBUTES_OF_SYS}
            yield from tops & MODULES_THAT_TELL_ABOUT_THE_RUNNING_PYTHON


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
        if module not in {TARGET, *LIBRARY_ANSWERS}
        for what in _what_depends_on_the_running_python(tree)
    }

    assert found == allowed


def test_only_the_target_uses_the_modules_that_answer_for_it():
    users = {
        path.stem
        for path in PACKAGE.glob("*.py")
        if path.stem not in LIBRARY_ANSWERS
        for node in ast.walk(ast.parse(path.read_bytes()))
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
        for name in [
            *(getattr(node, "module", None) or "").split("."),
            *alias.name.split("."),
        ]
        if name in LIBRARY_ANSWERS
    }

    assert users == {TARGET}
