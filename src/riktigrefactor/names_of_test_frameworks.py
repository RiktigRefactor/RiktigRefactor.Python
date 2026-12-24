"""Names that unittest and pytest look up by spelling: they run, or pass a value to, whatever has such a name.

unittest's and pytest's names count in every file: pytest collects any file that its command line names, whatever the
file is called and whether or not the workspace mentions pytest. A decorated function counts as a possible fixture only
where the workspace may define fixtures (see uses_pytest).
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from riktigrefactor.names_of_frameworks import framework_name_role
from riktigrefactor.source_files import files_under

if TYPE_CHECKING:
    from riktigrefactor.workspace import SourceFile, Workspace

_MODULE_NAMES = frozenset(["load_tests", "setUpModule", "tearDownModule"])
_PYTEST_MODULE_NAMES = frozenset(
    [
        "setup_module",
        "teardown_module",
        "setup_function",
        "teardown_function",
        "collect_ignore",
        "collect_ignore_glob",
    ]
)
_PYTEST_METHOD_NAMES = frozenset(
    ["setup_class", "teardown_class", "setup_method", "teardown_method"]
)
_PYTEST_CONFIGURATION_FILES = frozenset(
    ["pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml"]
)
_FILES_THAT_MAY_CONFIGURE_PYTEST = frozenset(["pyproject.toml", "setup.cfg", "tox.ini"])
_SPELLS_PYTEST = re.compile(r"(?<!\w)_?pytest")
_OPTIONS_THAT_CHANGE_COLLECTED_NAMES = re.compile(r"python_functions|python_classes")


def role_of_a_module_global(
    name: str, workspace: Workspace, file: SourceFile
) -> str | None:
    """Why unittest, pytest, or another framework would use a global of the file because of its name alone."""
    role = module_name_role(name)
    if role is not None:
        return f"unittest finds a function of a module by its name, {role}"
    role = pytest_name_role(name, uses_pytest(workspace).collected_names_are_configured)
    if role is not None:
        return f"pytest finds a global of a module by its name, {role}"
    role = framework_name_role(name, file)
    if role is not None:
        return f"a framework may find a global of a module by its name, {role}"
    return None


def module_name_role(name: str) -> str | None:
    """What a module-level definition does because of its name alone, for unittest."""
    return f"as {name}" if name in _MODULE_NAMES else None


def is_found_in_a_class(name: str) -> bool:
    return name.startswith("test")


@dataclass(frozen=True)
class PytestUse:
    may_define_fixtures: bool
    """A decorated function may be a fixture, which tests ask for by its name."""
    collected_names_are_configured: bool
    """`python_functions` or `python_classes` may set which names pytest collects, so any name may be collected."""


def uses_pytest(workspace: Workspace) -> PytestUse:
    """Fixtures may be defined where a file spells `pytest` (an import, a plugin, a hook such as `pytest_configure`),
    where a file is named as pytest finds tests and plugins by default (`test_*.py`, `*_test.py`, `conftest.py`), or
    where a configuration file of pytest is there. A configuration file of pytest, or another file of the workspace
    (`-o python_functions=...`), may set which names pytest collects. Computed once per workspace.
    """
    cached = workspace.analysis_cache.get("pytest use")
    if cached is None:
        cached = _pytest_use(workspace)
        workspace.analysis_cache["pytest use"] = cached
    return cached


def _pytest_use(workspace: Workspace) -> PytestUse:
    texts = [file.text for file in workspace.files.values()] + list(
        workspace.scripts.values()
    )
    configured = False
    may_define_fixtures = any(
        _is_named_like_a_test_file(path) for path in workspace.files
    ) or any(_SPELLS_PYTEST.search(text) for text in texts)
    for path in _files_that_may_configure_pytest(workspace.root):
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.name in _PYTEST_CONFIGURATION_FILES or "pytest" in text:
            may_define_fixtures = True
            configured = configured or bool(
                _OPTIONS_THAT_CHANGE_COLLECTED_NAMES.search(text)
            )
    if not configured:
        configured = any(
            _OPTIONS_THAT_CHANGE_COLLECTED_NAMES.search(text) for text in texts
        )  # `-o python_functions=...`
    return PytestUse(may_define_fixtures, configured)


def _is_named_like_a_test_file(path: str) -> bool:
    name = path.rpartition("/")[2]
    return (
        name == "conftest.py"
        or (name.startswith("test_") and name.endswith(".py"))
        or name.endswith("_test.py")
    )


def _files_that_may_configure_pytest(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    names = _PYTEST_CONFIGURATION_FILES | _FILES_THAT_MAY_CONFIGURE_PYTEST
    return [path for path in files_under(root) if path.name in names]


def pytest_name_role(name: str, collected_names_are_configured: bool) -> str | None:
    """What a module-level or class-level name does for pytest because of its spelling alone: pytest collects
    `test*` functions and `Test*` classes, and calls hooks (`pytest_*`) and xunit-style setup by name.
    """
    if (
        name in _PYTEST_MODULE_NAMES
        or name in _PYTEST_METHOD_NAMES
        or name.startswith("pytest")
    ):
        return f"as {name}"
    if collected_names_are_configured:
        return f"as {name}, which pytest's configuration may collect"
    if name.startswith("test"):
        return "as a test"
    return "as a test class" if name.startswith("Test") else None


def may_be_fixture(
    function: ast.AST, is_proven_not_a_fixture: Callable[[ast.expr], bool]
) -> bool:
    """`@pytest.fixture`, however it is spelled (`fx = pytest.fixture`, a wrapper, a plugin's own `fixture`):
    tests and other fixtures ask for it with a parameter of the same name, and `usefixtures` and `getfixturevalue`
    with a string. Any decorator counts, unless it is proven not to be one.
    """
    return any(
        not is_proven_not_a_fixture(decorator)
        for decorator in getattr(function, "decorator_list", [])
    )


def gets_arguments_by_name(
    function: ast.AST,
    class_name: str | None,
    is_proven_not_a_fixture: Callable[[ast.expr], bool],
    collected_names_are_configured: bool,
) -> bool:
    """A test, a method of a test class, a possible fixture, or a hook, which pytest calls with the fixtures and
    `parametrize` arguments that its parameters name.
    """
    if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    if collected_names_are_configured or may_be_fixture(
        function, is_proven_not_a_fixture
    ):
        return True
    if class_name is not None and class_name.startswith("Test"):
        return True
    return function.name.startswith(("test", "pytest_"))
